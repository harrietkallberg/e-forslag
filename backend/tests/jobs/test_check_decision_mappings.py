"""Mappings may only use the closed national Status set (ADR 0005)."""

import unittest

from etl.transform.decision_mapping import unknown_national_status


class UnknownNationalStatusTests(unittest.TestCase):
    def test_flags_standardized_decision_outside_the_eight(self):
        unknown = unknown_national_status(
            [
                {
                    "municipality_safe_name": "falun",
                    "raw_decision": "Avslag",
                    "standardized_decision": "Avslag",
                }
            ]
        )
        self.assertEqual(unknown, {"Avslag"})

    def test_accepts_the_eight_CONTEXT_Status_names(self):
        unknown = unknown_national_status(
            [
                {"standardized_decision": "Avvisat utan publicering"},
                {"standardized_decision": "Utreds ej, för få röster"},
                {"standardized_decision": "Ej längre listad"},
                {"standardized_decision": "Genomförs ej"},
                {"standardized_decision": "Utredning pågår"},
                {"standardized_decision": "Beslut fattat"},
                {"standardized_decision": "Röstning pågår"},
                {"standardized_decision": "Genomförs"},
            ]
        )
        self.assertEqual(unknown, set())


if __name__ == "__main__":
    unittest.main()
