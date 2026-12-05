import pytest
import requests

import standard_feeds
from standard_feeds import (
    feed_urls,
    fetch_details,
    fetch_listed,
    parse_details,
    parse_list_rows,
)

KOMMUN = {
    "id": "ange-2260",
    "base_url": "https://e-tjanster.ange.se/forslag/",
    "service_number": "428",
}


class Response:
    def __init__(self, json_data=None, text="", status=200):
        self._json = json_data
        self.text = text
        self.status_code = status

    def json(self):
        if self._json is None:
            raise ValueError("not JSON")
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


class Http:
    """Answers each URL (without its cache-buster) from a list of responses."""

    def __init__(self, answers):
        self.answers = {url: list(responses) for url, responses in answers.items()}
        self.asked = []

    def __call__(self, url, timeout):
        url = url.split("?")[0]
        self.asked.append(url)
        answer = self.answers[url].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


ACTIVE = "https://e-tjanster.ange.se/forslag/activedata/428"
ARCHIVED = "https://e-tjanster.ange.se/forslag/archiveddata/428"


def test_feed_urls_come_from_the_base_url_and_service_number():
    assert feed_urls(KOMMUN) == (ACTIVE, ARCHIVED)


def test_list_rows_become_forslag_fields():
    active = parse_list_rows([[18700, "Ny park", "2027-01-15", "3", ""]], "active")
    archived = parse_list_rows(
        [[18659, "Vindpark", "  Utreds  ", "2026-12-02 00:00:00", 168, ""]], "archived"
    )

    assert active == [
        {
            "id": "18700",
            "title": "Ny park",
            "end_date": "2027-01-15",
            "votes": 3,
            "etikett": None,
            "voting_open": True,
        }
    ]
    assert archived == [
        {
            "id": "18659",
            "title": "Vindpark",
            "end_date": "2026-12-02",
            "votes": 168,
            "etikett": "  Utreds  ",
            "voting_open": False,
        }
    ]


def test_rows_without_an_id_are_skipped():
    assert parse_list_rows([[None, "x", "2026-01-01", 1], "junk", [1, 2]], "active") == []


def test_both_feeds_are_listed_together():
    http = Http(
        {
            ACTIVE: [Response({"rows": [[2, "Öppen", "2027-01-01", 1]]})],
            ARCHIVED: [Response({"rows": [[1, "Stängd", "Utreds", "2026-01-01", 5]]})],
        }
    )

    listed = fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)

    assert [(f["id"], f["voting_open"]) for f in listed] == [("2", True), ("1", False)]


def test_a_transient_feed_error_is_retried():
    waits = []
    http = Http(
        {
            ACTIVE: [requests.ConnectionError("refused"), Response(status=503), Response({"rows": []})],
            ARCHIVED: [Response({"rows": []})],
        }
    )

    assert fetch_listed(KOMMUN, http_get=http, sleep=waits.append) == []
    assert waits == [2, 10]


def test_a_feed_that_keeps_failing_raises():
    http = Http({ACTIVE: [requests.ConnectionError("refused")] * 3})

    with pytest.raises(requests.ConnectionError):
        fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)


@pytest.mark.parametrize(
    "answer", [Response(status=404), Response(status=500), Response(text="<html>")]
)
def test_a_feed_that_answers_wrongly_fails_without_a_retry(answer):
    http = Http({ACTIVE: [answer]})

    with pytest.raises((requests.HTTPError, ValueError)):
        fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)
    assert http.asked == [ACTIVE]


def test_a_feed_with_rows_but_none_usable_fails_the_fetch():
    http = Http(
        {
            ACTIVE: [Response({"rows": [[2, "Öppen", "2027-01-01", 1]]})],
            ARCHIVED: [Response({"rows": [[1, "Ändrad form"], {"id": 3}]})],
        }
    )

    with pytest.raises(ValueError, match="no usable rows"):
        fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)


def test_an_empty_feed_is_not_an_error():
    http = Http(
        {
            ACTIVE: [Response({"rows": []})],
            ARCHIVED: [Response({"rows": [[1, "Stängd", "Utreds", "2026-01-01", 5]]})],
        }
    )

    assert [f["id"] for f in fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)] == ["1"]


def test_a_failing_archived_feed_fails_the_fetch():
    http = Http(
        {ACTIVE: [Response({"rows": []})], ARCHIVED: [Response({"rows": "nope"})]}
    )

    with pytest.raises(ValueError):
        fetch_listed(KOMMUN, http_get=http, sleep=lambda s: None)


DETAIL_PAGE = """
<html><body>
<p><strong>Status</strong> Beslutat</p>
<p><strong>Beskrivning</strong><br>Första stycket med <em>betoning</em>.<br>Andra stycket.</p>
<p><strong>Bifogade filer</strong><br><a href="/forslag/file/488861/0">karta.png</a></p>
</body></html>
"""


def test_details_are_the_body_and_attachment_links():
    assert parse_details(DETAIL_PAGE, "https://e-tjanster.ange.se/forslag/") == {
        "body": "Första stycket med betoning.\nAndra stycket.",
        "attachments": [
            {"name": "karta.png", "url": "https://e-tjanster.ange.se/forslag/file/488861/0"}
        ],
    }


def test_a_page_without_labels_has_no_body_and_no_attachments():
    assert parse_details("<html><body><p>Hej</p></body></html>", "https://k.se/") == {
        "body": None,
        "attachments": [],
    }


def test_details_are_read_from_the_forslag_page():
    url = "https://e-tjanster.ange.se/forslag/show/12590"
    http = Http({url: [Response(text=DETAIL_PAGE)]})

    details = fetch_details(KOMMUN["base_url"], "12590", http_get=http, sleep=lambda s: None)

    assert http.asked == [url]
    assert details["attachments"][0]["name"] == "karta.png"


def test_a_failed_detail_page_raises():
    http = Http({"https://k.se/forslag/show/1": [Response(status=500)]})

    with pytest.raises(requests.HTTPError):
        fetch_details("https://k.se/forslag/", "1", http_get=http, sleep=lambda s: None)


def test_the_detail_pause_is_taken_before_each_page():
    waits = []
    http = Http({"https://k.se/forslag/show/1": [Response(text="<p></p>")]})

    fetch_details("https://k.se/forslag/", "1", http_get=http, sleep=waits.append)

    assert waits == [standard_feeds.DETAIL_PAGE_PAUSE]
