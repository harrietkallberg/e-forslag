"""Markdown shadow review artifact generated from the evaluation table."""

import unittest

from etl.transform.amne_shadow_report import render_shadow_report


def _row(**overrides):
    base = {
        "municipality_safe_name": "umea-2480",
        "matter_id": "1",
        "title": "Fler cyklar",
        "current_amne": "Park",
        "candidate_amne": "Trafik",
        "cosine_score": 0.72,
        "classification_summary": "Bygg en cykelväg i Umeå.",
        "public_summary": "Bygg en cykelväg längs älven.",
        "summary_status": "complete",
        "summary_status_reason": None,
        "description": "En lång källtext som inte ska dumpas i huvudtabellen " * 8,
    }
    base.update(overrides)
    return base


class ShadowReportTests(unittest.TestCase):
    def test_includes_summary_metrics_and_review_sections(self):
        rows = [
            _row(matter_id="1", municipality_safe_name="umea-2480"),
            _row(
                matter_id="2",
                municipality_safe_name="falun-2080",
                current_amne="Trafik",
                candidate_amne="Trafik",
                cosine_score=0.81,
            ),
            _row(
                matter_id="3",
                municipality_safe_name="gavle-2180",
                candidate_amne=None,
                cosine_score=0.41,
            ),
            _row(
                matter_id="4",
                municipality_safe_name="kiruna-2584",
                current_amne="Trafik",
                candidate_amne=None,
                cosine_score=None,
                classification_summary=None,
                public_summary=None,
                summary_status="unsummarizable",
                summary_status_reason="no_concrete_proposal",
            ),
            _row(
                matter_id="5",
                municipality_safe_name="umea-2480",
                cosine_score=0.56,
                current_amne="Park",
                candidate_amne="Trafik",
            ),
        ]
        report = render_shadow_report(rows, threshold=0.55)

        self.assertIn("# Shadow Ämne review", report)
        self.assertIn("sample size", report.lower())
        self.assertIn("5", report)
        self.assertIn("Changed classifications", report)
        self.assertIn("Borderline scores", report)
        self.assertIn("Unsummarizable cases", report)
        self.assertIn("Representative sample", report)
        self.assertIn("Potentially suspicious cases", report)
        self.assertIn("no_concrete_proposal", report)
        self.assertIn("umea-2480", report)
        self.assertIn("falun-2080", report)
        self.assertNotIn(rows[0]["description"][:80], report.split("## Changed")[0])

    def test_separates_summary_quality_from_classifier_quality(self):
        report = render_shadow_report(
            [_row()],
            threshold=0.55,
        )
        self.assertIn("classification_summary", report)
        self.assertIn("public_summary", report)
        self.assertIn("Current production Ämne", report)


if __name__ == "__main__":
    unittest.main()
