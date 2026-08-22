"""Municipality list-fetch seam: fail-hard active, soft archived (#29)."""

import unittest
from unittest.mock import Mock

from etl.extract.url_fetch import fetch_municipality_lists, fetch_proposal_details


class FetchMunicipalityListsTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()