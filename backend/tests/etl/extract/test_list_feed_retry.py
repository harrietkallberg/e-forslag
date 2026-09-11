"""A refused connection on a list feed is retried; a real error is not (#113).

On 2026-09-11 two Kommuner on one shared host (`194.71.24.x`) answered the
first list-feed request with `[Errno 111] Connection refused`, were answering
HTTP 200 again shortly after, and still cost a whole day each: the fetch was a
single attempt. What these tests pin is the line between the two kinds of
failure, because retrying is only worth anything on one side of it:

* **transient** — the host was not there for a moment. Connection refused,
  reset or unresolvable; a timeout; a 502/503/504 from whatever sits in front
  of the portal. Asking again, a little later, is the fix.
* **real** — the host was there and said something wrong. A 4xx, a body that
  is not JSON, a feed with no `rows` list. Asking again gets the same answer
  and only delays the failure the Kommun has to record anyway.

The sleep is injected, so nothing here waits; the waits the job would have
taken are what gets asserted.
"""

from __future__ import annotations

import unittest

import requests
from fakes import FeedResponse

from etl.extract.url_fetch import (
    LIST_FEED_RETRY_WAITS,
    fetch_municipality_for_sync,
    fetch_municipality_lists,
)

BASE_URL = "https://e-tjanster.example.se/forslag"
ACTIVE_URL = f"{BASE_URL}/activedata/1"
ARCHIVED_URL = f"{BASE_URL}/archiveddata/1"
BOTH_FEEDS = {"active_url": ACTIVE_URL, "archived_url": ARCHIVED_URL, "base_url": BASE_URL}

ACTIVE_ROWS = [["101", "Ett aktivt förslag", "2026-12-01", 3]]
ARCHIVED_ROWS = [["202", "Ett avslutat förslag", "Bifallen", "2025-03-01", 214]]


def refused():
    """What `requests` raises for the 2026-09-11 incident."""
    return requests.ConnectionError(
        "HTTPSConnectionPool(host='e-tjanster.example.se', port=443): "
        "Max retries exceeded ([Errno 111] Connection refused)"
    )


class StatusResponse:
    """A response whose status `raise_for_status` turns into an HTTPError."""

    def __init__(self, status_code):
        self.status_code = status_code

    def raise_for_status(self):
        raise requests.HTTPError(f"{self.status_code} Server says no", response=self)

    def json(self):  # pragma: no cover - never reached past raise_for_status
        raise AssertionError("an error response must not be parsed")


class BodyResponse:
    """A 200 whose body is not the feed: `json` raises, or returns the wrong shape."""

    def __init__(self, *, body=None, not_json=False):
        self._body = body
        self._not_json = not_json

    def raise_for_status(self):
        return None

    def json(self):
        if self._not_json:
            raise requests.JSONDecodeError("Expecting value", "<html>", 0)
        return self._body


class ScriptedPortal:
    """Both list feeds, each answering from its own script of outcomes.

    An outcome is a response or an exception to raise. The last outcome in a
    script repeats, so `ScriptedPortal(active=[refused()])` is a host that
    refuses every time. Detail pages always answer, and are counted apart.
    """

    def __init__(self, *, active=None, archived=None, detail_error=None):
        self._scripts = {
            "activedata": list(active or [FeedResponse(ACTIVE_ROWS)]),
            "archiveddata": list(archived or [FeedResponse(ARCHIVED_ROWS)]),
        }
        self.detail_error = detail_error
        self.requests: dict[str, int] = {"activedata": 0, "archiveddata": 0, "show": 0}

    def __call__(self, url, timeout=30):
        for feed, script in self._scripts.items():
            if f"/{feed}/" in url:
                self.requests[feed] += 1
                outcome = script.pop(0) if len(script) > 1 else script[0]
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome
        self.requests["show"] += 1
        if self.detail_error is not None:
            raise self.detail_error
        return BodyResponse(body=None)


def fetch_lists(portal, *, strict=False):
    sleeps: list[float] = []
    result = fetch_municipality_lists(
        BOTH_FEEDS, http_get=portal, strict=strict, sleep=sleeps.append
    )
    return result, sleeps


class ATransientFailureRecoversInsideTheFetch(unittest.TestCase):
    def test_a_refused_connection_then_success_returns_the_feed(self):
        """The 2026-09-11 incident, as it should have gone."""
        portal = ScriptedPortal(active=[refused(), FeedResponse(ACTIVE_ROWS)])

        result, sleeps = fetch_lists(portal)

        self.assertEqual([p["proposal_id"] for p in result.active], ["101"])
        self.assertEqual(portal.requests["activedata"], 2)
        self.assertEqual(sleeps, [LIST_FEED_RETRY_WAITS[0]])
        self.assertTrue(result.orphan_stamp_allowed)

    def test_a_reset_mid_body_then_success_returns_the_feed(self):
        """A reset after the headers arrived, while the body was streaming.

        `requests` raises `ChunkedEncodingError` for it, which is neither a
        `ConnectionError` nor a `Timeout`, so it needs naming on its own. It is
        still the "reset" the issue asks to retry.
        """
        mid_body = requests.exceptions.ChunkedEncodingError(
            "Connection broken: ConnectionResetError(104, 'Connection reset by peer')"
        )
        self.assertNotIsInstance(mid_body, (requests.ConnectionError, requests.Timeout))
        portal = ScriptedPortal(active=[mid_body, FeedResponse(ACTIVE_ROWS)])

        result, sleeps = fetch_lists(portal)

        self.assertEqual([p["proposal_id"] for p in result.active], ["101"])
        self.assertEqual(portal.requests["activedata"], 2)
        self.assertEqual(sleeps, [LIST_FEED_RETRY_WAITS[0]])

    def test_every_transient_kind_is_retried(self):
        transient = {
            "connection refused": refused(),
            "connection reset": requests.ConnectionError("Connection reset by peer"),
            "reset mid-body": requests.exceptions.ChunkedEncodingError("Connection broken"),
            "dns": requests.ConnectionError("Failed to resolve 'e-tjanster.example.se'"),
            "connect timeout": requests.ConnectTimeout("connect timed out"),
            "read timeout": requests.ReadTimeout("read timed out"),
            "socket-level refusal": ConnectionRefusedError(111, "Connection refused"),
            "socket-level timeout": TimeoutError("timed out"),
            "502": StatusResponse(502),
            "503": StatusResponse(503),
            "504": StatusResponse(504),
        }
        for kind, outcome in transient.items():
            with self.subTest(kind):
                portal = ScriptedPortal(active=[outcome, FeedResponse(ACTIVE_ROWS)])

                result, sleeps = fetch_lists(portal)

                self.assertEqual(len(result.active), 1)
                self.assertEqual(portal.requests["activedata"], 2)
                self.assertEqual(len(sleeps), 1)

    def test_the_waits_back_off(self):
        """Two failures, then an answer: both waits taken, in order, longer each time."""
        portal = ScriptedPortal(active=[refused(), refused(), FeedResponse(ACTIVE_ROWS)])

        result, sleeps = fetch_lists(portal)

        self.assertEqual(len(result.active), 1)
        self.assertEqual(sleeps, list(LIST_FEED_RETRY_WAITS))
        self.assertEqual(sorted(sleeps), sleeps)

    def test_the_archived_feed_is_retried_too_and_keeps_the_orphan_stamp(self):
        """A recovered archived feed is a complete one, so reconcile may delist."""
        portal = ScriptedPortal(archived=[refused(), FeedResponse(ARCHIVED_ROWS)])

        result, sleeps = fetch_lists(portal)

        self.assertEqual([p["proposal_id"] for p in result.archived], ["202"])
        self.assertTrue(result.orphan_stamp_allowed)
        self.assertEqual(portal.requests["archiveddata"], 2)
        self.assertEqual(len(sleeps), 1)


class ARealErrorIsNotRetried(unittest.TestCase):
    def test_a_4xx_is_raised_on_the_first_attempt(self):
        for status in (400, 401, 403, 404, 410, 429):
            with self.subTest(status=status):
                portal = ScriptedPortal(active=[StatusResponse(status)])

                with self.assertRaises(requests.HTTPError):
                    fetch_lists(portal)

                self.assertEqual(portal.requests["activedata"], 1)

    def test_a_5xx_outside_the_gateway_three_is_not_retried(self):
        """502/503/504 are something in front of the portal; a 500 is the
        portal itself failing on this request, and the issue retries only the
        three."""
        portal = ScriptedPortal(active=[StatusResponse(500)])

        with self.assertRaises(requests.HTTPError):
            fetch_lists(portal)

        self.assertEqual(portal.requests["activedata"], 1)

    def test_an_invalid_feed_is_not_retried(self):
        for label, response in {
            "no rows list": BodyResponse(body={"unexpected": []}),
            "no usable rows": BodyResponse(body={"rows": [["123"]]}),
            "not json": BodyResponse(not_json=True),
        }.items():
            with self.subTest(label):
                portal = ScriptedPortal(active=[response])
                sleeps: list[float] = []

                with self.assertRaises(ValueError):
                    fetch_municipality_lists(
                        BOTH_FEEDS, http_get=portal, sleep=sleeps.append
                    )

                self.assertEqual(portal.requests["activedata"], 1)
                self.assertEqual(sleeps, [])

    def test_an_unclassified_exception_is_not_retried(self):
        """Only the named kinds earn a second request; anything else is a bug
        or a real error, and is raised as it was before."""
        portal = ScriptedPortal(active=[RuntimeError("something else entirely")])

        with self.assertRaises(RuntimeError):
            fetch_lists(portal)

        self.assertEqual(portal.requests["activedata"], 1)


class ThreeFailedAttemptsRaise(unittest.TestCase):
    def test_the_active_feed_raises_after_its_third_attempt(self):
        portal = ScriptedPortal(active=[refused()])

        with self.assertRaises(requests.ConnectionError):
            fetch_lists(portal)

        self.assertEqual(portal.requests["activedata"], 3)
        # Nothing was fetched after the active feed failed.
        self.assertEqual(portal.requests["archiveddata"], 0)

    def test_no_wait_is_taken_after_the_last_attempt(self):
        """Sleeping after the final failure would only delay the next Kommun."""
        portal = ScriptedPortal(active=[refused()])
        sleeps: list[float] = []

        with self.assertRaises(requests.ConnectionError):
            fetch_municipality_lists(BOTH_FEEDS, http_get=portal, sleep=sleeps.append)

        self.assertEqual(sleeps, list(LIST_FEED_RETRY_WAITS))
        self.assertEqual(len(sleeps), 3 - 1)

    def test_an_exhausted_archived_feed_softens_only_after_its_retries(self):
        """ADR 0002's rule is unchanged, and applied after the retries: the
        Kommun still syncs its active feed, and reconcile may delist nothing."""
        portal = ScriptedPortal(archived=[StatusResponse(503)])

        result, sleeps = fetch_lists(portal)

        self.assertEqual(portal.requests["archiveddata"], 3)
        self.assertEqual(len(sleeps), 2)
        self.assertEqual(result.archived, [])
        self.assertFalse(result.orphan_stamp_allowed)
        self.assertEqual(len(result.active), 1)

    def test_an_exhausted_archived_feed_still_raises_when_strict(self):
        portal = ScriptedPortal(archived=[refused()])

        with self.assertRaises(requests.ConnectionError):
            fetch_lists(portal, strict=True)

        self.assertEqual(portal.requests["archiveddata"], 3)


class DetailPagesAreNotRetried(unittest.TestCase):
    """Each Förslag has one, behind a half-second rate limit, and an unavailable
    page already keeps the stored text rather than blanking it. Retrying them
    would multiply the sync's dominant cost for nothing it does not already
    handle."""

    def test_a_refused_detail_page_is_asked_for_once(self):
        portal = ScriptedPortal(
            archived=[FeedResponse([])], detail_error=refused()
        )
        sleeps: list[float] = []

        fetched = fetch_municipality_for_sync(
            "sundsvall-2281", BOTH_FEEDS, http_get=portal, sleep=sleeps.append
        )

        self.assertEqual(portal.requests["show"], 1)
        self.assertEqual(sleeps, [])
        (item,) = fetched.proposals
        self.assertFalse(item["_detail_fetch_succeeded"])


if __name__ == "__main__":
    unittest.main()
