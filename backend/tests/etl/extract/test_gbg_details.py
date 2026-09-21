"""Göteborg's detail page, and the three ways it can answer (ADR 0016).

The markup below is trimmed from the live portal, keeping the structure the
parser actually keys on: `div.field` wrapping a `div.title` label and a
`div.value`. The two things worth pinning are that the description is read off
the **label**, not a position or an ASP.NET control id, and that asking the
wrong feed is a 200 rather than an error — the failure mode that would
otherwise return nothing for 98% of the corpus while looking like it worked.
"""

from __future__ import annotations

import unittest

from etl.extract.gbg_fetch import (
    FEED_ID_BY_STATUS,
    fetch_goteborg_details,
    fetch_goteborg_for_sync,
    feed_ids_for_status,
)


def _field(label: str, value_html: str) -> str:
    return (
        '<div class="field GenericField">'
        f'<div class="title">\n    {label}\n  </div>'
        f'<div class="value">{value_html}</div>'
        "</div>"
    )


MATTER_PAGE = (
    "<html><body><div class='list'>"
    + _field("Förslaget gäller", "Trafik och kommunikationer")
    + _field("Rubrik", "Förbud för budmopeder")
    + _field("Sammanfattning", "Cykelbanor är för cyklister")
    + _field("Registrerat av", "Anna Pålsson (Mina Sidor)")
    + _field(
        "Hela förslaget",
        "<div class='tf wrapper'>Första stycket.<br>Andra stycket.</div>",
    )
    + _field("Resultat", "För få underskrifter")
    + "</div></body></html>"
)

#: What the portal serves for a matter that lives on a different feed.
WRONG_FEED_PAGE = (
    "<html><body><h1>Ogiltigt ärende</h1>"
    "<p>Klicka här för att välja ett nytt ärende.</p></body></html>"
)


class Response:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self):
        return None


class Recorder:
    """An http_get that serves `MATTER_PAGE` on one feed and nothing on the rest."""

    def __init__(self, live_feed_id: int = 2):
        self.live_feed_id = live_feed_id
        self.urls: list[str] = []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        if f"FeedId={self.live_feed_id}&" in url:
            return Response(MATTER_PAGE)
        return Response(WRONG_FEED_PAGE)


def _no_sleep(_seconds):
    return None


class FeedIdForStatus(unittest.TestCase):
    def test_each_known_status_maps_to_one_feed(self):
        for status, feed_id in FEED_ID_BY_STATUS.items():
            with self.subTest(status=status):
                self.assertEqual(feed_ids_for_status(status), (feed_id,))

    def test_unknown_status_probes_every_feed(self):
        # Göteborg owns this vocabulary and can add to it. A label we have not
        # seen must cost requests, never cost the Förslag its description.
        self.assertCountEqual(
            feed_ids_for_status("Något nytt"), set(FEED_ID_BY_STATUS.values())
        )

    def test_status_is_read_untrimmed(self):
        self.assertEqual(feed_ids_for_status("  Godkänd arkiverad  "), (2,))


class FetchDetails(unittest.TestCase):
    def test_reads_hela_forslaget_by_label(self):
        details = fetch_goteborg_details(
            "13218", "Godkänd arkiverad", http_get=Recorder(), sleep=_no_sleep
        )
        self.assertEqual(details, {"description": "Första stycket.\nAndra stycket."})

    def test_never_reads_the_submitters_name(self):
        # The page shows it; nothing may carry it off the page.
        details = fetch_goteborg_details(
            "13218", "Godkänd arkiverad", http_get=Recorder(), sleep=_no_sleep
        )
        self.assertNotIn("Pålsson", repr(details))

    def test_known_status_costs_exactly_one_request(self):
        recorder = Recorder()
        fetch_goteborg_details(
            "13218", "Godkänd arkiverad", http_get=recorder, sleep=_no_sleep
        )
        self.assertEqual(len(recorder.urls), 1)
        self.assertIn("FeedId=2&ItemId=13218", recorder.urls[0])

    def test_unknown_status_finds_the_matter_on_another_feed(self):
        recorder = Recorder(live_feed_id=3)
        details = fetch_goteborg_details(
            "13575", "Väntar på något nytt", http_get=recorder, sleep=_no_sleep
        )
        self.assertEqual(details["description"], "Första stycket.\nAndra stycket.")
        self.assertTrue(len(recorder.urls) > 1)

    def test_a_matter_on_no_feed_is_a_failure_not_an_empty_description(self):
        # Distinguishable from a Förslag that genuinely has no body: None here
        # keeps `_detail_fetch_succeeded=False`, which protects stored text.
        def always_wrong(url, timeout=None):
            return Response(WRONG_FEED_PAGE)

        self.assertIsNone(
            fetch_goteborg_details(
                "999", "Godkänd arkiverad", http_get=always_wrong, sleep=_no_sleep
            )
        )

    def test_a_rendered_page_without_the_body_label_is_a_failure(self):
        """The dangerous reading is "this Förslag has no body".

        A page that renders every other field but not this one means Göteborg
        renamed, removed or failed to render it — not that the text is empty.
        Reporting success here writes NULL over stored text, so one upstream
        rename would blank all 1,746 bodies on the next --full. Returning None
        instead preserves what is stored.
        """
        page = "<html><body><div class='list'>" + _field("Rubrik", "Bara en rubrik") + "</div></body></html>"

        def rendered(url, timeout=None):
            return Response(page)

        self.assertIsNone(
            fetch_goteborg_details(
                "1", "Godkänd arkiverad", http_get=rendered, sleep=_no_sleep
            )
        )

    def test_the_label_present_but_empty_is_an_answer(self):
        """An empty *value* under the right label is the Kommun's own answer."""
        page = (
            "<html><body><div class='list'>"
            + _field("Rubrik", "En rubrik")
            + _field("Hela förslaget", "<div class='tf wrapper'></div>")
            + "</div></body></html>"
        )

        def rendered(url, timeout=None):
            return Response(page)

        self.assertEqual(
            fetch_goteborg_details(
                "1", "Godkänd arkiverad", http_get=rendered, sleep=_no_sleep
            ),
            {"description": None},
        )

    def test_http_failure_soft_fails_but_raises_under_strict(self):
        def boom(url, timeout=None):
            raise RuntimeError("connection reset")

        self.assertIsNone(
            fetch_goteborg_details(
                "1", "Godkänd arkiverad", http_get=boom, sleep=_no_sleep
            )
        )
        with self.assertRaises(RuntimeError):
            fetch_goteborg_details(
                "1", "Godkänd arkiverad", http_get=boom, strict=True, sleep=_no_sleep
            )


class FetchForSync(unittest.TestCase):
    ITEMS = [
        {"MatterId": 1, "Rubrik": "Aktiv", "Status": "Samlar underskrifter", "Resultat": ""},
        {"MatterId": 2, "Rubrik": "Arkiverad", "Status": "Godkänd arkiverad", "Resultat": "Genomförs ej"},
    ]

    def _fetch(self, monkey, **kwargs):
        import etl.extract.gbg_fetch as gbg

        original = gbg._fetch_goteborg_raising
        gbg._fetch_goteborg_raising = lambda api_key: list(self.ITEMS)
        try:
            return fetch_goteborg_for_sync("key", http_get=monkey, sleep=_no_sleep, **kwargs)
        finally:
            gbg._fetch_goteborg_raising = original

    def test_active_and_archived_sets_come_from_status(self):
        result = self._fetch(Recorder())
        self.assertEqual(result.active_matter_ids, frozenset({"1"}))
        self.assertEqual(result.archived_matter_ids, frozenset({"2"}))
        self.assertTrue(result.orphan_stamp_allowed)

    def test_detail_statuses_holds_the_archive_back_without_blanking_it(self):
        recorder = Recorder()
        result = self._fetch(recorder, detail_statuses=["Samlar underskrifter"])
        by_id = {str(item["MatterId"]): item for item in result.proposals}

        self.assertTrue(by_id["2"]["_detail_fetch_skipped"])
        # Held back means "we did not ask", never "we asked and got nothing".
        self.assertNotIn("_detail_fetch_succeeded", by_id["2"])
        self.assertNotIn("description", by_id["2"])
        self.assertFalse(by_id["1"]["_detail_fetch_skipped"])
        self.assertTrue(all("ItemId=1" in url for url in recorder.urls))

    def test_an_unchanged_archived_forslag_is_skipped_once_it_has_text(self):
        existing = {
            "2": {
                "content_hash": "same",
                "title": "Arkiverad",
                "raw_decision": "Genomförs ej",
                "end_date": None,
                "voting_active": False,
                "description": "redan hämtad",
            }
        }
        result = self._fetch(Recorder(), existing_state=existing)
        by_id = {str(item["MatterId"]): item for item in result.proposals}
        self.assertTrue(by_id["2"]["_detail_fetch_skipped"])

    def test_full_refetch_overrides_the_skip(self):
        existing = {
            "2": {
                "content_hash": "same",
                "title": "Arkiverad",
                "raw_decision": "Genomförs ej",
                "end_date": None,
                "voting_active": False,
                "description": "redan hämtad",
            }
        }
        result = self._fetch(Recorder(), existing_state=existing, full_refetch=True)
        by_id = {str(item["MatterId"]): item for item in result.proposals}
        self.assertFalse(by_id["2"]["_detail_fetch_skipped"])


if __name__ == "__main__":
    unittest.main()
