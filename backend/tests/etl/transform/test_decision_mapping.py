"""Status and progress_num stamping from decision_mappings (#62)."""

import unittest

from etl.transform.decision_mapping import apply_standardized_decision


class ApplyStandardizedDecisionTests(unittest.TestCase):
    def test_unmapped_status_writes_null_progress_num_when_none_exists(self):
        proposal = apply_standardized_decision(
            {"voting_active": False, "raw_decision": "Okänd kommunetikett"},
            {"mappings": {}},
        )
        self.assertIsNone(proposal["standardized_decision"])
        self.assertIsNone(proposal["progress_num"])

    def test_unmapped_status_keeps_existing_progress_num(self):
        proposal = apply_standardized_decision(
            {
                "voting_active": False,
                "raw_decision": "Okänd kommunetikett",
                "progress_num": 2,
            },
            {"mappings": {}},
        )
        self.assertIsNone(proposal["standardized_decision"])
        self.assertEqual(proposal["progress_num"], 2)

    def test_avvisat_utan_publicering_always_null_progress_num(self):
        proposal = apply_standardized_decision(
            {
                "voting_active": False,
                "raw_decision": "Avvisad",
                "progress_num": 1,
            },
            {
                "mappings": {
                    "Avvisad": {
                        "standardized_decision": "Avvisat utan publicering",
                        "progress_num": 1,
                    }
                }
            },
        )
        self.assertEqual(proposal["standardized_decision"], "Avvisat utan publicering")
        self.assertIsNone(proposal["progress_num"])

    def test_ej_langre_listad_keeps_existing_progress_num(self):
        proposal = apply_standardized_decision(
            {
                "voting_active": False,
                "raw_decision": "Ej längre listad",
                "progress_num": 2,
            },
            {
                "mappings": {
                    "Ej längre listad": {
                        "standardized_decision": "Ej längre listad",
                        "progress_num": 4,
                    }
                }
            },
        )
        self.assertEqual(proposal["standardized_decision"], "Ej längre listad")
        self.assertEqual(proposal["progress_num"], 2)

    def test_ej_langre_listad_writes_null_progress_num_when_none_exists(self):
        proposal = apply_standardized_decision(
            {"voting_active": False, "raw_decision": "Ej längre listad"},
            {
                "mappings": {
                    "Ej längre listad": {
                        "standardized_decision": "Ej längre listad",
                        "progress_num": 4,
                    }
                }
            },
        )
        self.assertEqual(proposal["standardized_decision"], "Ej längre listad")
        self.assertIsNone(proposal["progress_num"])

    def test_mapped_visitor_status_keeps_mapping_progress_num(self):
        proposal = apply_standardized_decision(
            {"voting_active": False, "raw_decision": "Beslutad"},
            {
                "mappings": {
                    "Beslutad": {
                        "standardized_decision": "Beslut fattat",
                        "progress_num": 3,
                    }
                }
            },
        )
        self.assertEqual(proposal["standardized_decision"], "Beslut fattat")
        self.assertEqual(proposal["progress_num"], 3)


if __name__ == "__main__":
    unittest.main()
