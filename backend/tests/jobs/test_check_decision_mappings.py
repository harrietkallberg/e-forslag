"""Mappings may only use the closed national Status set (ADR 0005)."""

import json
import unittest
from pathlib import Path

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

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

        # Phase 1a put eslint in front of the Node suite. What this test is for
        # is that `npm test` still runs the maintained suite, not the exact
        # command line, so it asserts on the tail rather than the whole string.
        self.assertTrue(
            package["scripts"]["test"].endswith("node --test api/lib/*.test.js"),
            package["scripts"]["test"],
        )
        self.assertEqual(
            package["scripts"]["test:aggregation"],
            "python -m pytest tests/etl tests/jobs tests/migration -q",
        )


@needs_database
class DecisionMappingReaderTests(unittest.TestCase):
    """The three readers against a real Postgres, in a disposable schema.

    These used to test explicit pagination, because PostgREST capped a response
    at about 1,000 rows and a silent truncation here would hide an unmapped
    label. SQL has no such cap (ADR 0007), so what is left to protect is the
    filtering and the ordering — checked where they now live.
    """

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase1b_checkmap")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")

    def add_municipality(self, safe_name, code, *, in_system=True):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (%s, %s, %s, %s)",
                (code, safe_name, safe_name.title(), in_system),
            )

    def add_proposal(self, safe_name, matter_id, *, raw_decision, voting_active=False):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision,"
                " voting_active) VALUES (%s, %s, %s, %s)",
                (safe_name, matter_id, raw_decision, voting_active),
            )

    def add_mapping(self, safe_name, raw_decision, standardized="Beslut fattat"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                (safe_name, raw_decision, standardized),
            )

    def test_readers_accept_empty_tables(self):
        self.assertEqual(fetch_municipalities(self.conn), [])
        self.assertEqual(fetch_finished_proposal_decisions(self.conn), [])
        self.assertEqual(fetch_decision_mappings(self.conn), [])

    def test_finished_proposal_reader_keeps_its_voting_and_raw_decision_filters(self):
        self.add_municipality("kommun-1", 1)
        self.add_proposal("kommun-1", "a", raw_decision="Finished municipal decision")
        self.add_proposal("kommun-1", "b", raw_decision="Still open", voting_active=True)
        self.add_proposal("kommun-1", "c", raw_decision=None)

        fetched = fetch_finished_proposal_decisions(self.conn)

        self.assertEqual(len(fetched), 1)
        self.assertEqual(fetched[0]["raw_decision"], "Finished municipal decision")

    def test_municipality_reader_returns_every_kommun_in_safe_name_order(self):
        self.add_municipality("gavle-2180", 2180)
        self.add_municipality("falun-2080", 2080, in_system=False)

        fetched = fetch_municipalities(self.conn)

        self.assertEqual(
            [row["safe_name"] for row in fetched], ["falun-2080", "gavle-2180"]
        )
        self.assertFalse(fetched[0]["in_system"])

    def test_mapping_reader_returns_the_pair_and_its_national_status(self):
        self.add_municipality("kommun-1", 1)
        self.add_mapping("kommun-1", "Beslutad", "Beslut fattat")

        self.assertEqual(
            fetch_decision_mappings(self.conn),
            [
                {
                    "municipality_safe_name": "kommun-1",
                    "raw_decision": "Beslutad",
                    "standardized_decision": "Beslut fattat",
                }
            ],
        )

    def test_the_readers_feed_compute_missing_map_end_to_end(self):
        self.add_municipality("covered-kommun", 1)
        self.add_municipality("late-kommun", 2)
        self.add_proposal("covered-kommun", "a", raw_decision="Beslutad")
        self.add_proposal("late-kommun", "b", raw_decision="Aldrig mappad")
        self.add_mapping("covered-kommun", "Beslutad")

        missing = compute_missing_map(
            fetch_municipalities(self.conn),
            fetch_finished_proposal_decisions(self.conn),
            fetch_decision_mappings(self.conn),
        )

        self.assertFalse(missing["covered-kommun"])
        self.assertTrue(missing["late-kommun"])


class ComputeMissingMapTests(unittest.TestCase):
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

    def test_a_mapping_for_the_kommun_clears_the_flag(self):
        missing = compute_missing_map(
            [{"safe_name": "covered-kommun", "in_system": True}],
            [
                {
                    "municipality_safe_name": "covered-kommun",
                    "raw_decision": "Beslutad",
                }
            ],
            [{"municipality_safe_name": "covered-kommun", "raw_decision": "Beslutad"}],
        )

        self.assertFalse(missing["covered-kommun"])

    def test_another_kommuns_mapping_does_not_cover_this_one(self):
        missing = compute_missing_map(
            [{"safe_name": "late-kommun", "in_system": True}],
            [{"municipality_safe_name": "late-kommun", "raw_decision": "Beslutad"}],
            [{"municipality_safe_name": "other-kommun", "raw_decision": "Beslutad"}],
        )

        self.assertTrue(missing["late-kommun"])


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
