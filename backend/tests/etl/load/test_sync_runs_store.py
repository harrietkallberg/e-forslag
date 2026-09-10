"""`NeonSyncRunsStore` against the real `sync_runs` / `sync_raw_payloads`.

The memory double in `tests/jobs/test_sync_runs.py` says what the job does with
the bookkeeping; this says the SQL and its constraints agree — the CHECK that a
failed run must carry an error, the JSONB round-trip, the survivability that
keeps a counter's failure from taking the run down with it, and the one write
that is deliberately *not* survivable.

`ASessionThatGoesAwayMidRun` at the bottom is issue #109 itself, reproduced by
killing the store's backend with `pg_terminate_backend` — which is what Neon's
scale-to-zero does to a session that sat idle through a Kommun's archive walk.
It keeps the old behaviour as a test too, because the other cases only mean
something against it.

Skipped without DATABASE_URL_UNPOOLED, which is the case in CI. What can be
said without Postgres is said in `test_sync_runs_survivability.py`, which runs
everywhere; what is left here is what only a real database can answer — the
CHECK constraint, the JSONB round trip, the foreign keys, and what actually
happens to a session the server has taken away.
"""

import unittest

import psycopg
from neon_test_schema import (
    DATABASE_URL,
    connect_to_temporary_schema,
    drop_schema,
    needs_database,
)

from etl.infra.db import ReconnectingConnection, connect
from etl.load.sync_runs_store import (
    FAILED,
    NEVER_FINISHED_ERROR,
    RUNNING,
    SUCCEEDED,
    NeonSyncRunsStore,
)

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



@needs_database
class ASessionThatGoesAwayMidRun(unittest.TestCase):
    """Issue #109 against a real Postgres session, killed the way Neon kills it.

    Neon suspends an idle compute after five minutes and the sync goes idle
    *inside* a Kommun — state read, then minutes of rate-limited HTTP, then the
    write. `pg_terminate_backend` from a second connection is that, on demand:
    the backend disappears while the client still believes it holds a session,
    which is what produced *"SSL connection has been closed unexpectedly"* in the
    failing run and *"the connection is closed"* in every Kommun after it.

    The first test here is the bug, kept because it is the only thing that says
    what the rest are worth. The others are the three deliverables.
    """

    OTHER_MUNICIPALITY = "hogsby-821"

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase2_dropped_session")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.executemany(
                "INSERT INTO municipalities (municipality_code, safe_name,"
                " proper_name, in_system) VALUES (%s, %s, %s, true)",
                [(2080, MUNICIPALITY, "Falun"), (821, self.OTHER_MUNICIPALITY, "Högsby")],
            )
        self.sessions: list = []

    def tearDown(self):
        for session in self.sessions:
            try:
                session.close()
            except Exception:
                pass

    # -- the two kinds of connection the store can be handed -----------------

    def open_session(self):
        """A session of its own, on this test's throwaway schema."""
        session = connect(DATABASE_URL)
        self.apply_search_path(session)
        self.sessions.append(session)
        return session

    def apply_search_path(self, session):
        with session.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')

    def reconnecting_session(self, *, idle_check_seconds):
        """What `jobs.sync_proposals` holds, pointed at the throwaway schema.

        `idle_check_seconds=0` checks before every operation, which is the
        Kommun that comes back from its walk to a suspended compute;
        a large value is the drop landing on the write itself, with no chance
        to notice it first.
        """
        def open_session():
            # A new session starts on the default search_path, so the factory
            # puts it back on this test's throwaway schema every time.
            session = connect(DATABASE_URL)
            self.apply_search_path(session)
            self.sessions.append(session)
            return session

        conn = ReconnectingConnection(open_session, idle_check_seconds=idle_check_seconds)
        self.addCleanup(conn.close)
        return conn

    def kill_the_backend(self, conn):
        """Take the compute away, as Neon does, without telling the client."""
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid() AS pid")
            pid = cur.fetchone()["pid"]
        with self.conn.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(%s)", (pid,))

    def runs(self, municipality_safe_name=None):
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM sync_runs"
                + (" WHERE municipality_safe_name = %s" if municipality_safe_name else "")
                + " ORDER BY started_at",
                (municipality_safe_name,) if municipality_safe_name else (),
            )
            return cur.fetchall()

    # -- the bug ------------------------------------------------------------

    def test_on_a_raw_connection_the_failure_cannot_be_recorded_at_all(self):
        """What the national sync did: 8 succeeded, 1 orphaned `running`, 0 failed.

        Kept as a test because every other test in this class is only worth
        something against it. The Kommun that was walking dies, its `fail` is
        issued on the session that just died and is swallowed, and the Kommun
        after it cannot even open a run row.
        """
        session = self.open_session()
        store = NeonSyncRunsStore(session)
        run_id = store.start(MUNICIPALITY)

        self.kill_the_backend(session)  # the walk outlasts the compute

        with self.assertRaises(psycopg.OperationalError):
            store.land_raw_payload(run_id, MUNICIPALITY, {"items": []})
        store.fail(run_id, error="SSL connection has been closed unexpectedly")

        (orphan,) = self.runs(MUNICIPALITY)
        self.assertEqual(orphan["status"], RUNNING)  # forever
        self.assertIsNone(orphan["finished_at"])
        # And the next Kommun never starts: the connection is shared state, so
        # per-Kommun isolation does not isolate this.
        with self.assertRaises(psycopg.OperationalError):
            store.start(self.OTHER_MUNICIPALITY)

    # -- deliverable 1: reconnect on use ------------------------------------

    def test_a_kommun_whose_compute_went_away_during_its_walk_still_syncs(self):
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        run_id = store.start(MUNICIPALITY)

        self.kill_the_backend(conn)

        store.land_raw_payload(run_id, MUNICIPALITY, {"items": [{"proposal_id": "1"}]})
        store.succeed(run_id, rows_seen=1, rows_upserted=1)

        (run,) = self.runs(MUNICIPALITY)
        self.assertEqual(run["status"], SUCCEEDED)
        self.assertEqual(run["rows_upserted"], 1)

    def test_the_kommuner_after_it_are_no_longer_taken_down_with_it(self):
        """Motala and Högsby, the 44 Kommuner that never ran."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)

        self.kill_the_backend(conn)

        run_id = store.start(self.OTHER_MUNICIPALITY)
        store.succeed(run_id, rows_seen=0, rows_upserted=0)

        (run,) = self.runs(self.OTHER_MUNICIPALITY)
        self.assertEqual(run["status"], SUCCEEDED)

    def test_a_reconnected_session_is_a_new_session(self):
        """Which is why anything session-scoped has to come from the factory.
        The ETL sets none in production — it runs on the pooled endpoint, where
        transaction mode forbids session state — but a test's `search_path` is
        exactly the kind of thing that would silently not survive."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        self.kill_the_backend(conn)

        with conn.cursor() as cur:
            cur.execute("SELECT current_schema() AS schema")
            self.assertEqual(cur.fetchone()["schema"], self.schema)

    def test_a_drop_inside_a_transaction_is_never_resumed_on_a_new_session(self):
        """The hard constraint, against a real session.

        The two-table Förslag write is one transaction on purpose (ADR 0008).
        Kill the backend between its halves and the proxy must not hand the
        second half a fresh session: that would commit it on a connection that
        never saw the first, and call a torn write a success. It raises, the
        Kommun fails, and neither half is in the database.
        """
        conn = self.reconnecting_session(idle_check_seconds=0)

        with self.assertRaises(psycopg.OperationalError):
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO sync_runs (municipality_safe_name) VALUES (%s)",
                        (MUNICIPALITY,),
                    )
                self.kill_the_backend(conn)  # between the two halves
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO sync_runs (municipality_safe_name) VALUES (%s)",
                        (self.OTHER_MUNICIPALITY,),
                    )

        # One session for the whole transaction — the one that died. None was
        # opened to carry the second half.
        self.assertEqual(len(self.sessions), 1)
        self.assertEqual(self.runs(), [])  # neither half committed
        # And the refusal was about the open transaction, not about the rest of
        # the run: the next Kommun's first operation gets a live session.
        NeonSyncRunsStore(conn).start(self.OTHER_MUNICIPALITY)
        self.assertEqual(len(self.runs(self.OTHER_MUNICIPALITY)), 1)

    # -- deliverable 2: a failed run is recordable when the connection failed --

    def test_a_drop_on_the_write_itself_fails_that_kommun_and_records_it(self):
        """The drop the check cannot get ahead of. The Kommun fails — that part
        is per-Kommun isolation working — but its failure reaches `sync_runs`
        instead of dying with the session."""
        conn = self.reconnecting_session(idle_check_seconds=10_000)
        store = NeonSyncRunsStore(conn)
        run_id = store.start(MUNICIPALITY)

        self.kill_the_backend(conn)

        with self.assertRaises(psycopg.OperationalError) as caught:
            store.land_raw_payload(run_id, MUNICIPALITY, {"items": []})
        store.fail(run_id, error=caught.exception)

        (run,) = self.runs(MUNICIPALITY)
        self.assertEqual(run["status"], FAILED)
        self.assertIn("terminating connection", run["error"])
        self.assertIsNotNone(run["finished_at"])

    def test_the_landing_is_still_the_write_that_stops_the_kommun(self):
        """Reaching for a live session is for counters. A landing the database
        refuses still raises on the first attempt, so nothing transforms a
        payload the database never took."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        run_id = store.start(MUNICIPALITY)

        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            store.land_raw_payload(run_id, "no-such-kommun", {"items": []})

    # -- REQUIRED 3 of the review: the session's state decides, not the class --

    def test_a_statement_refused_on_a_healthy_session_is_not_re_issued(self):
        """A lock or statement timeout is an `OperationalError` in psycopg
        3.3.5, exactly like the `AdminShutdown` a suspend produces. What tells
        them apart is that psycopg leaves the connection open after the first
        two, which this shows against a real session: the bookkeeping write is
        refused, logged, and not re-issued, and the session is kept."""
        for setting in ("lock_timeout", "statement_timeout"):
            with self.subTest(setting):
                conn = self.reconnecting_session(idle_check_seconds=0)
                store = NeonSyncRunsStore(conn)
                run_id = store.start(MUNICIPALITY)
                with conn.cursor() as cur:
                    cur.execute(f"SET {setting} = '300ms'")
                pid = self.backend_of(conn)
                opened = len(self.sessions)

                # Another connection holds the row, so the UPDATE is refused on
                # the store's perfectly healthy session.
                with self.assertLogs("etl.load.sync_runs_store", "WARNING") as logged:
                    with self.conn.transaction(), self.conn.cursor() as holder:
                        holder.execute(
                            "SELECT id FROM sync_runs WHERE id = %s FOR UPDATE", (run_id,)
                        )
                        store.succeed(run_id, rows_seen=1, rows_upserted=1)

                # The warning carries psycopg's own reason for the refusal.
                reason = "due to " + setting.replace("_", " ")
                self.assertTrue(
                    any(reason in line for line in logged.output), logged.output
                )
                self.assertFalse(conn.closed)  # psycopg kept the session
                self.assertEqual(len(self.sessions), opened)  # none was thrown away
                self.assertEqual(self.backend_of(conn), pid)  # it is the same one
                self.assertEqual(self.status_of(run_id), RUNNING)  # not re-issued

    def backend_of(self, conn) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid() AS pid")
            return cur.fetchone()["pid"]

    def status_of(self, run_id) -> str:
        with self.conn.cursor() as cur:
            cur.execute("SELECT status FROM sync_runs WHERE id = %s", (run_id,))
            return cur.fetchone()["status"]

    # -- deliverable 3: a stuck `running` row is detectable -------------------

    def test_a_run_that_never_finished_is_visible_to_the_next_one(self):
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        died = store.start(MUNICIPALITY)
        self.kill_the_backend(conn)  # the job goes away without closing the row

        self.assertEqual(
            [str(run["id"]) for run in store.unfinished_runs(MUNICIPALITY)], [died]
        )

    def test_the_next_run_settles_it_rather_than_leaving_it_reading_as_live(self):
        """`norrkoping-581` is still `running` in production. Tonight's run is
        the thing that can tell it is not: it is here, so the previous one is
        not in progress."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        died = store.start(MUNICIPALITY)
        self.kill_the_backend(conn)

        current = store.start(MUNICIPALITY)

        settled, running = self.runs(MUNICIPALITY)
        self.assertEqual(str(settled["id"]), died)
        self.assertEqual(settled["status"], FAILED)
        self.assertEqual(settled["error"], NEVER_FINISHED_ERROR)
        # Nobody knows when it died, so no time is claimed for it. When it was
        # settled is the next row's `started_at`.
        self.assertIsNone(settled["finished_at"])
        self.assertGreaterEqual(running["started_at"], settled["started_at"])
        # The CHECK constraint is satisfied by a never-finished row like any
        # other failure: it says why, which is the whole requirement.
        self.assertEqual(str(running["id"]), current)
        self.assertEqual(running["status"], RUNNING)
        self.assertEqual(
            [str(run["id"]) for run in store.unfinished_runs(MUNICIPALITY)], [current]
        )

    def test_a_closed_run_is_left_exactly_as_it_closed(self):
        """Only `running` rows are settled: a Kommun's real history is evidence
        about its feed and must not be rewritten by tomorrow's run."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        first = store.start(MUNICIPALITY)
        store.fail(first, error="archived feed returned 503", rows_seen=4)

        store.start(MUNICIPALITY)

        settled, _current = self.runs(MUNICIPALITY)
        self.assertEqual(settled["status"], FAILED)
        self.assertIn("503", settled["error"])
        self.assertEqual(settled["rows_seen"], 4)

    def test_another_kommuns_open_run_is_left_alone(self):
        """53 Kommuner sync one after another; opening Falun's row must not
        settle the row of a Kommun that is legitimately mid-sync."""
        conn = self.reconnecting_session(idle_check_seconds=0)
        store = NeonSyncRunsStore(conn)
        elsewhere = store.start(self.OTHER_MUNICIPALITY)

        store.start(MUNICIPALITY)

        (untouched,) = self.runs(self.OTHER_MUNICIPALITY)
        self.assertEqual(str(untouched["id"]), elsewhere)
        self.assertEqual(untouched["status"], RUNNING)

if __name__ == "__main__":
    unittest.main()
