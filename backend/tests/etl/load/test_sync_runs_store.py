"""`NeonSyncRunsStore` against the real `sync_runs` / `sync_raw_payloads`.

The memory double in `tests/jobs/test_sync_runs.py` says what the job does with
the bookkeeping; this says the SQL and its constraints agree — the CHECK that a
failed run must carry an error, the JSONB round-trip, the survivability that
keeps a counter's failure from taking the run down with it, and the one write
that is deliberately *not* survivable.

Skipped without DATABASE_URL_UNPOOLED, which is the case in CI. What can be
said without Postgres is said in `test_sync_runs_survivability.py`, which runs
everywhere; what is left here is what only a real database can answer — the
CHECK constraint, the JSONB round trip, and the foreign keys.
"""

import unittest

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

from etl.load.sync_runs_store import FAILED, RUNNING, SUCCEEDED, NeonSyncRunsStore

MUNICIPALITY = "falun-2080"


@needs_database
class NeonSyncRunsStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase2_sync_runs")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (2080, %s, 'Falun', true)",
                (MUNICIPALITY,),
            )
        self.store = NeonSyncRunsStore(self.conn)

    def runs(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM sync_runs ORDER BY started_at")
            return cur.fetchall()

    def payloads(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM sync_raw_payloads")
            return cur.fetchall()

    def test_a_started_run_is_open_and_unfinished(self):
        self.store.start(MUNICIPALITY)

        (run,) = self.runs()
        self.assertEqual(run["status"], RUNNING)
        self.assertIsNone(run["finished_at"])
        self.assertIsNotNone(run["started_at"])

    def test_succeeding_closes_the_run_with_its_counts(self):
        run_id = self.store.start(MUNICIPALITY)
        self.store.succeed(run_id, rows_seen=12, rows_upserted=11)

        (run,) = self.runs()
        self.assertEqual(run["status"], SUCCEEDED)
        self.assertEqual(run["rows_seen"], 12)
        self.assertEqual(run["rows_upserted"], 11)
        self.assertIsNone(run["error"])
        self.assertIsNotNone(run["finished_at"])

    def test_failing_records_the_error_the_check_constraint_demands(self):
        run_id = self.store.start(MUNICIPALITY)
        self.store.fail(run_id, error=RuntimeError("archived feed returned 503"))

        (run,) = self.runs()
        self.assertEqual(run["status"], FAILED)
        self.assertIn("503", run["error"])

    def test_a_failure_with_no_message_still_satisfies_the_constraint(self):
        run_id = self.store.start(MUNICIPALITY)
        self.store.fail(run_id, error=KeyError())

        (run,) = self.runs()
        self.assertEqual(run["status"], FAILED)
        self.assertTrue(run["error"])

    def test_the_database_refuses_a_failed_run_with_no_error(self):
        """The constraint is the point: a failure that cannot say why is
        indistinguishable from a Kommun that published nothing."""
        import psycopg

        with self.conn.cursor() as cur:
            with self.assertRaises(psycopg.errors.CheckViolation):
                cur.execute(
                    "INSERT INTO sync_runs (municipality_safe_name, status)"
                    " VALUES (%s, 'failed')",
                    (MUNICIPALITY,),
                )

    def test_a_landed_payload_round_trips_through_jsonb(self):
        run_id = self.store.start(MUNICIPALITY)
        payload = {
            "items": [{"proposal_id": "1", "title": "Förslag", "voting_active": True}],
            "active_matter_ids": ["1"],
            "archived_matter_ids": [],
            "orphan_stamp_allowed": True,
        }
        self.store.land_raw_payload(run_id, MUNICIPALITY, payload)

        (landed,) = self.payloads()
        self.assertEqual(landed["payload"], payload)
        self.assertEqual(str(landed["sync_run_id"]), run_id)

    def test_a_second_run_replaces_the_kommuns_payload_rather_than_appending(self):
        """One row per Kommun. The guarantee wanted is "the transform can be
        re-run over what this fetch saw", which needs the latest payload — not a
        history of them growing by the whole corpus every day."""
        first = self.store.start(MUNICIPALITY)
        self.store.land_raw_payload(first, MUNICIPALITY, {"items": ["old"]})
        second = self.store.start(MUNICIPALITY)
        self.store.land_raw_payload(second, MUNICIPALITY, {"items": ["new"]})

        (landed,) = self.payloads()
        self.assertEqual(landed["payload"], {"items": ["new"]})
        self.assertEqual(str(landed["sync_run_id"]), second)

    def test_bookkeeping_that_fails_does_not_take_the_run_down_with_it(self):
        """Failing to record a Kommun's failure must not stop the next Kommun.

        Two methods are excepted, and both are excepted deliberately: `start`
        runs before any work and its failure means the database is gone, and
        `land_raw_payload` writes the fetch rather than a count of it — see the
        test below."""
        run_id = self.store.start(MUNICIPALITY)
        # A run id that is not a uuid makes the UPDATE fail in the database.
        self.store.succeed("not-a-uuid", rows_seen=1, rows_upserted=1)
        self.store.fail("not-a-uuid", error="boom")

        # The connection is still usable and the real run still closes.
        self.store.succeed(run_id, rows_seen=1, rows_upserted=1)
        (run,) = self.runs()
        self.assertEqual(run["status"], SUCCEEDED)

    def test_a_landing_the_database_refuses_raises_rather_than_being_swallowed(self):
        """The one write here that is not survivable bookkeeping.

        Swallowing it would leave `jobs.sync_proposals` transforming, and
        `proposals` written, from a payload the database never took — losing
        the only copy of what the fetch saw. The Kommun fails instead, and the
        job moves to the next one."""
        import psycopg

        run_id = self.store.start(MUNICIPALITY)
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            self.store.land_raw_payload(run_id, "no-such-kommun", {"items": []})

        self.assertEqual(self.payloads(), [])


if __name__ == "__main__":
    unittest.main()
