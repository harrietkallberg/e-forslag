"""Mappings may only use the closed national Status set (ADR 0005)."""

import json
import unittest
from pathlib import Path

from etl.transform.decision_mapping import unknown_national_status
from jobs.check_decision_mappings import (
    compute_missing_map,
    fetch_decision_mappings,
    fetch_finished_proposal_decisions,
    fetch_municipalities,
)


class BackendTestCommandTests(unittest.TestCase):
    def test_backend_ci_runs_real_test_suites_without_production_jobs_or_secrets(self):
        repository = Path(__file__).resolve().parents[3]
        workflow = (repository / ".github" / "workflows" / "backend-tests.yml").read_text()

        self.assertIn("pull_request:", workflow)
        self.assertIn("push:", workflow)
        self.assertIn("npm test", workflow)
        self.assertIn("npm run test:aggregation", workflow)
        self.assertIn("pytest", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("schedule:", workflow)
        for production_job in (
            "sync-proposals",
            "embed-classify-proposals",
            "check-decision-mappings",
        ):
            self.assertNotIn(production_job, workflow)

    def test_public_backend_test_commands_target_the_current_maintained_suites(self):
        backend_directory = Path(__file__).resolve().parents[2]
        package = json.loads((backend_directory / "package.json").read_text())

        self.assertEqual(package["scripts"]["test"], "node --test api/lib/*.test.js")
        self.assertEqual(
            package["scripts"]["test:aggregation"],
            "python -m pytest tests/etl tests/jobs tests/migration -q",
        )


class FakeSupabase:
    """In-memory external Supabase boundary with its production 1,000-row page cap."""

    def __init__(self, tables, *, failing_ranges=None, unstable_unordered=False):
        self.tables = tables
        self.failing_ranges = failing_ranges or {}
        self.unstable_unordered = unstable_unordered

    def table(self, name):
        return FakeSupabaseQuery(self, name)


class FakeSupabaseQuery:
    def __init__(self, supabase, table):
        self.supabase = supabase
        self.table = table
        self.bounds = (0, 999)
        self.filters = []
        self.order_columns = []

    @property
    def not_(self):
        return self

    def select(self, columns):
        return self

    def eq(self, column, value):
        self.filters.append(lambda row: row.get(column) == value)
        return self

    def is_(self, column, value):
        if value == "null":
            self.filters.append(lambda row: row.get(column) is not None)
        return self

    def range(self, start, end):
        self.bounds = (start, end)
        return self

    def order(self, column):
        self.order_columns.append(column)
        return self

    def execute(self):
        if self.bounds in self.supabase.failing_ranges.get(self.table, set()):
            raise ConnectionError(f"Supabase {self.table} page unavailable")
        rows = [
            row
            for row in self.supabase.tables.get(self.table, [])
            if all(predicate(row) for predicate in self.filters)
        ]
        start, end = self.bounds
        if self.order_columns:
            rows.sort(key=lambda row: tuple(str(row.get(column) or "") for column in self.order_columns))
        elif self.supabase.unstable_unordered and start:
            rows.reverse()

        class Response:
            data = rows[start : end + 1]

        return Response()


class DecisionMappingPaginationTests(unittest.TestCase):
    def test_public_readers_do_not_skip_rows_when_unordered_pages_change_order(self):
        cases = (
            (
                "municipalities",
                fetch_municipalities,
                lambda index: {"safe_name": f"kommun-{index:04}", "in_system": True},
                "safe_name",
                "kommun-1000",
            ),
            (
                "proposals",
                fetch_finished_proposal_decisions,
                lambda index: {
                    "municipality_safe_name": "kommun",
                    "matter_id": f"matter-{index:04}",
                    "raw_decision": f"Decision {index}",
                    "voting_active": False,
                },
                "raw_decision",
                "Decision 1000",
            ),
            (
                "decision_mappings",
                fetch_decision_mappings,
                lambda index: {
                    "municipality_safe_name": "kommun",
                    "raw_decision": f"Decision {index:04}",
                },
                "raw_decision",
                "Decision 1000",
            ),
        )

        for table, fetch_rows, make_row, field, last_value in cases:
            with self.subTest(table=table):
                supabase = FakeSupabase(
                    {table: [make_row(index) for index in range(1001)]},
                    unstable_unordered=True,
                )
                fetched = fetch_rows(supabase)

                self.assertEqual(len(fetched), 1001)
                self.assertEqual(len({row[field] for row in fetched}), 1001)
                self.assertIn(last_value, {row[field] for row in fetched})

    def test_public_readers_return_all_rows_at_exact_page_boundaries(self):
        cases = (
            (
                "municipalities",
                fetch_municipalities,
                lambda index: {"safe_name": f"kommun-{index}", "in_system": True},
            ),
            (
                "proposals",
                fetch_finished_proposal_decisions,
                lambda index: {
                    "municipality_safe_name": "kommun",
                    "raw_decision": f"Decision {index}",
                    "voting_active": False,
                },
            ),
            (
                "decision_mappings",
                fetch_decision_mappings,
                lambda index: {
                    "municipality_safe_name": "kommun",
                    "raw_decision": f"Decision {index}",
                },
            ),
        )

        for table, fetch_rows, make_row in cases:
            with self.subTest(table=table):
                supabase = FakeSupabase(
                    {table: [make_row(index) for index in range(2000)]}
                )
                self.assertEqual(len(fetch_rows(supabase)), 2000)

    def test_public_readers_accept_empty_result_sets(self):
        supabase = FakeSupabase({})

        self.assertEqual(fetch_municipalities(supabase), [])
        self.assertEqual(fetch_finished_proposal_decisions(supabase), [])
        self.assertEqual(fetch_decision_mappings(supabase), [])

    def test_public_readers_propagate_later_page_failures_instead_of_reporting_partial_data(self):
        cases = (
            (
                "municipalities",
                fetch_municipalities,
                {"safe_name": "kommun", "in_system": True},
            ),
            (
                "proposals",
                fetch_finished_proposal_decisions,
                {
                    "municipality_safe_name": "kommun",
                    "raw_decision": "Decision",
                    "voting_active": False,
                },
            ),
            (
                "decision_mappings",
                fetch_decision_mappings,
                {"municipality_safe_name": "kommun", "raw_decision": "Decision"},
            ),
        )

        for table, fetch_rows, row in cases:
            with self.subTest(table=table):
                supabase = FakeSupabase(
                    {table: [row] * 1001},
                    failing_ranges={table: {(1000, 1999)}},
                )
                with self.assertRaisesRegex(ConnectionError, f"{table} page unavailable"):
                    fetch_rows(supabase)

    def test_finished_proposal_reader_keeps_existing_voting_and_raw_decision_filters(self):
        supabase = FakeSupabase(
            {
                "proposals": [
                    {
                        "municipality_safe_name": "kommun",
                        "raw_decision": "Finished municipal decision",
                        "voting_active": False,
                    },
                    {
                        "municipality_safe_name": "kommun",
                        "raw_decision": "Still open for voting",
                        "voting_active": True,
                    },
                    {
                        "municipality_safe_name": "kommun",
                        "raw_decision": None,
                        "voting_active": False,
                    },
                ]
            }
        )

        fetched = fetch_finished_proposal_decisions(supabase)

        self.assertEqual(len(fetched), 1)
        self.assertEqual(fetched[0]["raw_decision"], "Finished municipal decision")

    def test_disconnected_kommun_is_never_flagged_for_an_unmapped_decision(self):
        missing = compute_missing_map(
            [{"safe_name": "disconnected-kommun", "in_system": False}],
            [
                {
                    "municipality_safe_name": "disconnected-kommun",
                    "raw_decision": "Unmapped decision",
                }
            ],
            [],
        )

        self.assertFalse(missing["disconnected-kommun"])

    def test_mapping_beyond_the_first_page_prevents_a_false_missing_decision_flag(self):
        mappings = [
            {
                "municipality_safe_name": "other-kommun",
                "raw_decision": f"Other decision {index}",
            }
            for index in range(1000)
        ]
        mappings.append(
            {
                "municipality_safe_name": "covered-kommun",
                "raw_decision": "Mapped beyond the first page",
            }
        )
        supabase = FakeSupabase({"decision_mappings": mappings})

        fetched = fetch_decision_mappings(supabase)
        missing = compute_missing_map(
            [{"safe_name": "covered-kommun", "in_system": True}],
            [
                {
                    "municipality_safe_name": "covered-kommun",
                    "raw_decision": "Mapped beyond the first page",
                }
            ],
            fetched,
        )

        self.assertEqual(len(fetched), 1001)
        self.assertFalse(missing["covered-kommun"])

    def test_unmapped_finished_forslag_beyond_the_first_page_flags_its_kommun(self):
        finished = [
            {
                "municipality_safe_name": "covered-kommun",
                "raw_decision": "Mapped decision",
                "voting_active": False,
            }
            for _ in range(1000)
        ]
        finished.append(
            {
                "municipality_safe_name": "late-kommun",
                "raw_decision": "Unmapped decision beyond first page",
                "voting_active": False,
            }
        )
        supabase = FakeSupabase({"proposals": finished})

        fetched = fetch_finished_proposal_decisions(supabase)
        missing = compute_missing_map(
            [{"safe_name": "late-kommun", "in_system": True}], fetched, []
        )

        self.assertEqual(len(fetched), 1001)
        self.assertTrue(missing["late-kommun"])

    def test_evaluates_connected_kommuner_beyond_the_first_supabase_page(self):
        municipalities = [
            {"safe_name": f"kommun-{index}", "in_system": True}
            for index in range(1001)
        ]
        supabase = FakeSupabase({"municipalities": municipalities})

        fetched = fetch_municipalities(supabase)
        missing = compute_missing_map(
            fetched,
            [
                {
                    "municipality_safe_name": "kommun-1000",
                    "raw_decision": "Unmapped municipal decision",
                }
            ],
            [],
        )

        self.assertEqual(len(fetched), 1001)
        self.assertTrue(missing["kommun-1000"])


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
