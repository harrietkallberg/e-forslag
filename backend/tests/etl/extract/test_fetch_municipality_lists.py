"""Municipality list-fetch seam: fail-hard active, soft archived (#29)."""

import unittest
from unittest.mock import Mock

from etl.extract.url_fetch import (
    fetch_municipality_for_sync,
    fetch_municipality_lists,
    fetch_proposal_details,
)
from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import sync_municipality_direct


class FetchMunicipalityListsTests(unittest.TestCase):
    def test_missing_active_feed_fails_instead_of_returning_an_empty_success(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {"rows": []}

        with self.assertRaisesRegex(ValueError, "active"):
            fetch_municipality_lists(
                {"archived_url": "https://example.se/forslag/archiveddata/1"},
                http_get=Mock(return_value=response),
            )

    def test_blank_active_feed_fails_instead_of_returning_an_empty_success(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {"rows": []}

        for active_url in (None, "", "   ", "\t\n"):
            with self.subTest(active_url=active_url):
                with self.assertRaisesRegex(ValueError, "active"):
                    fetch_municipality_lists(
                        {"active_url": active_url},
                        http_get=Mock(return_value=response),
                    )

    def test_active_http_failure_raises(self):
        http_get = Mock(side_effect=Exception("connection reset"))
        with self.assertRaises(Exception):
            fetch_municipality_lists(
                {
                    "active_url": "https://example.se/forslag/activedata/1",
                    "archived_url": "https://example.se/forslag/archiveddata/1",
                },
                http_get=http_get,
            )

    def test_empty_active_feed_succeeds(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {"rows": []}
        http_get = Mock(return_value=response)

        result = fetch_municipality_lists(
            {
                "active_url": "https://example.se/forslag/activedata/1",
                "archived_url": "https://example.se/forslag/archiveddata/1",
            },
            http_get=http_get,
        )
        self.assertEqual(result.active, [])
        self.assertTrue(result.orphan_stamp_allowed)

    def test_archived_failure_disallows_orphan_stamp_but_keeps_active(self):
        active_response = Mock()
        active_response.raise_for_status = Mock()
        active_response.json.return_value = {
            "rows": [["101", "Title", "2026-01-01", 3]],
        }

        def http_get(url, timeout=30):
            if "activedata" in url:
                return active_response
            raise Exception("archived down")

        result = fetch_municipality_lists(
            {
                "active_url": "https://example.se/forslag/activedata/1",
                "archived_url": "https://example.se/forslag/archiveddata/1",
            },
            http_get=http_get,
        )
        self.assertEqual(len(result.active), 1)
        self.assertEqual(result.active[0]["proposal_id"], "101")
        self.assertEqual(result.archived, [])
        self.assertFalse(result.orphan_stamp_allowed)

    def test_absent_archived_url_allows_orphan_stamp(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {"rows": []}
        http_get = Mock(return_value=response)

        result = fetch_municipality_lists(
            {"active_url": "https://example.se/forslag/activedata/1"},
            http_get=http_get,
        )
        self.assertTrue(result.orphan_stamp_allowed)
        self.assertEqual(result.archived, [])

    def test_archived_failure_raises_when_strict(self):
        active_response = Mock()
        active_response.raise_for_status = Mock()
        active_response.json.return_value = {
            "rows": [["101", "Title", "2026-01-01", 3]],
        }

        def http_get(url, timeout=30):
            if "activedata" in url:
                return active_response
            raise Exception("archived down")

        with self.assertRaises(Exception):
            fetch_municipality_lists(
                {
                    "active_url": "https://example.se/forslag/activedata/1",
                    "archived_url": "https://example.se/forslag/archiveddata/1",
                },
                http_get=http_get,
                strict=True,
            )

    def test_proposal_detail_failure_raises_when_strict(self):
        http_get = Mock(side_effect=Exception("show page down"))
        with self.assertRaises(Exception):
            fetch_proposal_details(
                "101",
                "https://example.se/forslag",
                http_get=http_get,
                strict=True,
            )

    def test_proposal_description_preserves_source_line_breaks(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.text = """
            <div>
              <strong>Beskrivning:</strong><br>
              Första raden.<br>
              Andra raden.<p>Tredje stycket.</p>
            </div>
        """

        result = fetch_proposal_details(
            "101",
            "https://example.se/forslag",
            http_get=Mock(return_value=response),
        )

        self.assertEqual(
            result["description"],
            "Första raden.\nAndra raden.\nTredje stycket.",
        )

    def test_proposal_description_keeps_inline_markup_on_same_line(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.text = """
            <div>
              <strong>Beskrivning:</strong><br>
              Första <strong>viktiga</strong> meningen med <a href="/mer">länk</a>.<br>
              Andra <em>tydliga</em> raden.
              <p>Tredje <span>stycket</span>.</p>
            </div>
        """

        result = fetch_proposal_details(
            "101",
            "https://example.se/forslag",
            http_get=Mock(return_value=response),
        )

        self.assertEqual(
            result["description"],
            "Första viktiga meningen med länk.\nAndra tydliga raden.\nTredje stycket.",
        )

    def test_active_parse_failure_raises(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.side_effect = ValueError("not json")
        http_get = Mock(return_value=response)

        with self.assertRaises(ValueError):
            fetch_municipality_lists(
                {"active_url": "https://example.se/forslag/activedata/1"},
                http_get=http_get,
            )


class FetchMunicipalityForSyncTests(unittest.TestCase):
    def test_strict_municipality_sync_fails_when_a_detail_page_is_unavailable(self):
        active_response = Mock()
        active_response.raise_for_status = Mock()
        active_response.json.return_value = {
            "rows": [["failed", "Temporarily unavailable", "2026-01-01", 3]]
        }

        def http_get(url, timeout=30):
            if "activedata" in url:
                return active_response
            raise ConnectionError("detail page temporarily unavailable")

        with self.assertRaisesRegex(ConnectionError, "temporarily unavailable"):
            fetch_municipality_for_sync(
                "ljusdal-2161",
                {
                    "active_url": "https://example.se/forslag/activedata/1",
                    "base_url": "https://example.se/forslag",
                },
                strict=True,
                http_get=http_get,
            )

    def test_failed_details_are_distinguished_from_successfully_empty_details(self):
        active_response = Mock()
        active_response.raise_for_status = Mock()
        active_response.json.return_value = {
            "rows": [
                ["failed", "Temporarily unavailable", "2026-01-01", 3],
                ["empty", "Genuinely empty", "2026-01-02", 4],
            ]
        }
        empty_detail_response = Mock()
        empty_detail_response.raise_for_status = Mock()
        empty_detail_response.text = "<html><body>No proposal details</body></html>"

        def http_get(url, timeout=30):
            if "activedata" in url:
                return active_response
            if url.endswith("/failed"):
                raise ConnectionError("detail page temporarily unavailable")
            return empty_detail_response

        fetched = fetch_municipality_for_sync(
            "ljusdal-2161",
            {
                "active_url": "https://example.se/forslag/activedata/1",
                "base_url": "https://example.se/forslag",
            },
            http_get=http_get,
        )

        proposals = {row["proposal_id"]: row for row in fetched.proposals}
        self.assertFalse(proposals["failed"]["_detail_fetch_succeeded"])
        self.assertTrue(proposals["empty"]["_detail_fetch_succeeded"])
        self.assertIsNone(proposals["empty"]["description"])
        self.assertIsNone(proposals["empty"]["summary"])
        self.assertEqual(proposals["empty"]["files"], [])
        self.assertEqual(fetched.active_matter_ids, frozenset({"failed", "empty"}))

    def test_unusable_active_feed_does_not_orphan_existing_forslag(self):
        existing = {
            "municipality_safe_name": "ljusdal-2161",
            "matter_id": "existing-forslag",
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "raw_decision": None,
            "rostlank": "https://example.se/forslag/show/existing-forslag",
            "description": "Previously fetched description",
            "summary": "Previously fetched summary",
            "classification_summary": "Generated classification summary",
            "public_summary": "Generated public summary",
            "summary_status": "complete",
            "amne": "Trafik",
            "files": [{"name": "proposal.pdf", "source_url": "https://example.se/file/1"}],
        }

        for payload in ({"unexpected": []}, {"rows": [{}]}, {"rows": [["123"]]}):
            for strict in (False, True):
                with self.subTest(payload=payload, strict=strict):
                    store = MemoryProposalsStore([existing])
                    response = Mock()
                    response.raise_for_status = Mock()
                    response.json.return_value = payload

                    with self.assertRaisesRegex(ValueError, "active"):
                        fetched = fetch_municipality_for_sync(
                            "ljusdal-2161",
                            {
                                "active_url": "https://example.se/forslag/activedata/1",
                                "base_url": "https://example.se/forslag",
                            },
                            strict=strict,
                            http_get=Mock(return_value=response),
                        )
                        sync_municipality_direct(
                            store,
                            municipality_safe_name="ljusdal-2161",
                            rows=fetched.proposals,
                            active_matter_ids=fetched.active_matter_ids,
                            archived_matter_ids=fetched.archived_matter_ids,
                            orphan_stamp_allowed=fetched.orphan_stamp_allowed,
                        )

                    # The store resolves Utfall on read beside Status (ADR 0015);
                    # an open Förslag has none.
                    self.assertEqual(
                        store.get("ljusdal-2161", "existing-forslag"),
                        {**existing, "utfall": None},
                    )


if __name__ == "__main__":
    unittest.main()
