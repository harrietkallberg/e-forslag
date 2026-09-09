"""Status from decision_mappings (#62), after ADR 0009 dropped progress_num."""

import unittest

from etl.transform.decision_mapping import (
    apply_standardized_decision,
    fetch_municipality_context,
    resolve_standardized_decision,
)


class ApplyStandardizedDecisionTests(unittest.TestCase):
    """The in-flight Status the sync needs to decide about Bifogade filer."""

    def test_unmapped_label_gets_no_status(self):
        proposal = apply_standardized_decision(
            {"voting_active": False, "raw_decision": "Okänd kommunetikett"},
            {"mappings": {}},
        )
        self.assertIsNone(proposal["standardized_decision"])

    def test_mapped_label_gets_its_national_status(self):
        proposal = apply_standardized_decision(
            {"voting_active": False, "raw_decision": "Beslutad"},
            {"mappings": {"Beslutad": {"standardized_decision": "Beslut fattat"}}},
        )
        self.assertEqual(proposal["standardized_decision"], "Beslut fattat")

    def test_still_open_means_rostning_pagar(self):
        """ADR 0011: this branch is not dead code — the view carries the same rule."""
        proposal = apply_standardized_decision(
            {"voting_active": True, "raw_decision": None}, {"mappings": {}}
        )
        self.assertEqual(proposal["standardized_decision"], "Röstning pågår")

    def test_the_etl_rule_is_broader_than_the_views_and_stays_that_way(self):
        """Unlike proposals_public, the stamp applies even with a raw_decision present.

        ADR 0011 keeps the two deliberately different and records why. Nothing
        persists this value, so the broader reading cannot publish anything.
        """
        proposal = apply_standardized_decision(
            {"voting_active": True, "raw_decision": "Något omappat"}, {"mappings": {}}
        )
        self.assertEqual(proposal["standardized_decision"], "Röstning pågår")

    def test_no_progress_num_is_ever_written(self):
        for row in (
            {"voting_active": True},
            {"voting_active": False, "raw_decision": "Beslutad"},
            {"voting_active": False, "raw_decision": "Okänd"},
        ):
            with self.subTest(row=row):
                proposal = apply_standardized_decision(
                    dict(row),
                    {"mappings": {"Beslutad": {"standardized_decision": "Beslut fattat"}}},
                )
                self.assertNotIn("progress_num", proposal)


class ResolveStandardizedDecisionTests(unittest.TestCase):
    """The read-side resolution, in the order proposals_public uses."""

    def test_delisting_wins_outright(self):
        self.assertEqual(
            resolve_standardized_decision(
                {"delisted_at": "2026-01-01T00:00:00+00:00", "raw_decision": "Beslutad"},
                "Beslut fattat",
            ),
            "Ej längre listad",
        )

    def test_open_and_silent_resolves_to_rostning_pagar(self):
        self.assertEqual(
            resolve_standardized_decision(
                {"raw_decision": None, "voting_active": True}, None
            ),
            "Röstning pågår",
        )

    def test_an_unmapped_label_stays_unresolved_even_while_open(self):
        """Narrower than the ETL stamp on purpose — ADR 0011's fail-closed half."""
        self.assertIsNone(
            resolve_standardized_decision(
                {"raw_decision": "Något omappat", "voting_active": True}, None
            )
        )

    def test_otherwise_the_mapping_decides(self):
        self.assertEqual(
            resolve_standardized_decision(
                {"raw_decision": "Beslutad", "voting_active": False}, "Beslut fattat"
            ),
            "Beslut fattat",
        )


class _FakeCursor:
    def __init__(self, recorder, results):
        self._recorder = recorder
        self._results = results
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self._recorder.append(sql)
        self._rows = self._results.pop(0)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, results):
        self.statements = []
        self._results = list(results)

    def cursor(self):
        return _FakeCursor(self.statements, self._results)


class FetchMunicipalityContextTests(unittest.TestCase):
    def test_reads_the_threshold_and_the_kommuns_mappings(self):
        conn = _FakeConn(
            [
                [{"voting_threshold": 50}],
                [{"raw_decision": "Beslutad", "standardized_decision": "Beslut fattat"}],
            ]
        )
        context = fetch_municipality_context(conn, "gavle-2180")
        self.assertEqual(context["threshold"], 50)
        self.assertEqual(
            context["mappings"]["Beslutad"]["standardized_decision"], "Beslut fattat"
        )

    def test_a_kommun_with_no_row_gets_a_zero_threshold(self):
        conn = _FakeConn([[], []])
        self.assertEqual(fetch_municipality_context(conn, "okand")["threshold"], 0)

    def test_it_does_not_select_the_dropped_progress_num_column(self):
        conn = _FakeConn([[], []])
        fetch_municipality_context(conn, "gavle-2180")
        self.assertNotIn("progress_num", " ".join(conn.statements))


if __name__ == "__main__":
    unittest.main()
