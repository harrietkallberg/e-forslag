"""Which `NeonSyncRunsStore` writes survive a failure, and which one does not.

`test_sync_runs_store.py` says the same things against the real database, and
says more — but it skips without DATABASE_URL_UNPOOLED, which is the case in
CI. The distinction it guards is the one most easily lost in a refactor:

* the **counter** writes are survivable, because failing to record a Kommun's
  failure must not stop the next Kommun from syncing;
* **landing the raw payload is not**, because a payload nothing stored must
  never become rows in `proposals` (phase-2 "raw first, transform second").

Neither needs Postgres to state: a connection whose `execute` raises is enough
to tell a swallowed write from a raised one. What genuinely does need a
database — that `sync_runs` CHECK-rejects a failed run with no error — stays in
`test_sync_runs_store.py`; this pins the half of that contract Python owns,
namely that `truncate_error` can never hand the constraint an empty string.

Since #109 there are two more things to keep apart, and both are here:

* **survivable is not the same as given up on.** A `fail` whose connection is
  what failed now reaches for a live session before it settles for a log line,
  and that one bookkeeping UPDATE is the only statement in the codebase allowed
  to be issued twice. A statement the *database* refused is not, and neither is
  a landing, on any session.
* **a run row that never closed is settled by the next run for the same
  Kommun**, so `running` stops meaning both "in progress" and "died".
"""

import unittest

import psycopg
from psycopg.conninfo import make_conninfo
from fakes import FakeClock, FakeConn, FakeSessions, fake_ping, operational_error

from etl.infra.db import ReconnectingConnection, connect
from etl.load.sync_runs_store import (
    FAILED,
    NEVER_FINISHED_ERROR,
    RUNNING,
    MemorySyncRunsStore,
    NeonSyncRunsStore,
    truncate_error,
)

MUNICIPALITY = "ljusdal-2161"
RUN_ID = "6a4c0a1e-0000-4000-8000-000000000000"


def proxy(open_connection):
    """What the job holds, over doubles: the double's own ping, a manual clock."""
    return ReconnectingConnection(open_connection, ping=fake_ping, clock=FakeClock())


class CounterWritesAreSurvivable(unittest.TestCase):
    """A bookkeeping write that fails is logged and the run carries on."""

    def setUp(self):
        self.conn = FakeConn(execute_error=RuntimeError("connection reset"))
        self.store = NeonSyncRunsStore(self.conn)

    def test_a_failed_succeed_does_not_raise(self):
        self.store.succeed(RUN_ID, rows_seen=3, rows_upserted=3)
        self.assertEqual(len(self.conn.statements), 1)

    def test_a_failed_fail_does_not_raise(self):
        """The worst case: the write that records a Kommun's failure fails too.
        It must still not take the other 52 Kommuner down."""
        self.store.fail(RUN_ID, error=RuntimeError("archived feed returned 503"))
        self.assertEqual(len(self.conn.statements), 1)

    def test_closing_a_run_that_was_never_opened_writes_nothing(self):
        """`start` returning None means there is no row to close."""
        self.store.succeed(None, rows_seen=0, rows_upserted=0)
        self.store.fail(None, error="boom")
        self.assertEqual(self.conn.statements, [])


class LandingTheRawPayloadIsNot(unittest.TestCase):
    """The exception to survivability, and the reason it is one."""

    def test_a_failed_landing_raises_instead_of_being_swallowed(self):
        conn = FakeConn(execute_error=RuntimeError("could not adapt payload"))
        store = NeonSyncRunsStore(conn)

        with self.assertRaises(RuntimeError):
            store.land_raw_payload(RUN_ID, MUNICIPALITY, {"items": []})

    def test_a_landing_that_succeeds_writes_one_upsert_for_the_kommun(self):
        conn = FakeConn()
        store = NeonSyncRunsStore(conn)

        store.land_raw_payload(RUN_ID, MUNICIPALITY, {"items": [{"proposal_id": "1"}]})

        (sql, params), = conn.statements
        self.assertIn("INSERT INTO sync_raw_payloads", sql)
        # One row per Kommun: the latest fetch replaces the last one rather
        # than appending a copy of the corpus every day.
        self.assertIn("ON CONFLICT (municipality_safe_name) DO UPDATE", sql)
        self.assertEqual(params[0], MUNICIPALITY)
        self.assertEqual(params[1], RUN_ID)


class TheErrorTextAFailedRunMustCarry(unittest.TestCase):
    """`sync_runs` CHECK-constrains a failed run to a non-empty error.

    The constraint itself is asserted against the real database in
    `test_sync_runs_store.py`. This is the half that can be checked anywhere:
    that nothing `truncate_error` returns can violate it.
    """

    def test_an_exception_with_no_message_still_yields_text(self):
        self.assertTrue(truncate_error(KeyError()))
        self.assertTrue(truncate_error(RuntimeError()))
        self.assertTrue(truncate_error(""))
        self.assertTrue(truncate_error(None))

    def test_whitespace_alone_is_not_a_message(self):
        self.assertTrue(truncate_error(RuntimeError("   ")).strip())

    def test_a_parser_that_raised_a_whole_response_body_is_capped(self):
        capped = truncate_error(RuntimeError("x" * 9000), limit=4000)
        self.assertEqual(len(capped), 4000)
        self.assertTrue(capped.endswith("…"))



class RecordingAFailureWhenTheConnectionIsWhatFailed(unittest.TestCase):
    """#109's worst case, and the one with no coverage before this.

    Norrköping's Kommun did not fail because its feed was broken; it failed
    because Neon had taken the compute away during the walk. So the write that
    would have recorded the failure was issued on the session that had just
    died, `_survivable` logged *"Could not record a failed run … the connection
    is closed"* and swallowed it, and what was left of that Kommun in the
    database was a `running` row that never changed.

    A run that failed has to be recordable *because* the connection failed, not
    in spite of it.
    """

    def test_a_fail_after_the_session_died_reaches_a_live_one(self):
        dead, healthy = FakeConn(), FakeConn()
        conn = proxy(FakeSessions(dead, healthy))
        store = NeonSyncRunsStore(conn)
        dead.close()

        store.fail(RUN_ID, error=RuntimeError("SSL connection has been closed"))

        (sql, params), = healthy.statements
        self.assertIn("UPDATE sync_runs SET status = %s", sql)
        self.assertEqual(params[0], FAILED)
        self.assertIn("SSL", params[1])
        self.assertEqual(params[-1], RUN_ID)

    def test_a_fail_whose_own_statement_dies_is_re_issued_on_a_new_session(self):
        """The drop that lands on the bookkeeping write itself. Reconnecting
        ahead of the statement cannot help here — only issuing it again can, and
        this one statement may be, because it is an idempotent UPDATE of one row
        by primary key, outside any transaction."""
        dies_on_the_write, healthy = FakeConn(dies_after=0), FakeConn()
        conn = proxy(FakeSessions(dies_on_the_write, healthy))
        store = NeonSyncRunsStore(conn)

        store.fail(RUN_ID, error=RuntimeError("archived feed returned 503"))

        self.assertEqual(len(dies_on_the_write.statements), 1)
        (sql, params), = healthy.statements
        self.assertIn("UPDATE sync_runs", sql)
        self.assertEqual(params[0], FAILED)
        self.assertIn("503", params[1])

    def test_a_statement_the_database_refused_is_not_re_issued(self):
        """The retry is for a lost session, not for a rejected statement. A
        malformed run id fails the same way on a new session, and reconnecting
        would throw away a live one to learn that."""
        refuses = FakeConn(execute_error=RuntimeError("invalid input syntax for uuid"))
        sessions = FakeSessions(refuses)
        conn = proxy(sessions)

        NeonSyncRunsStore(conn).fail("not-a-uuid", error="boom")

        self.assertEqual(len(refuses.statements), 1)
        self.assertEqual(len(sessions.opened), 1)

    def test_a_second_session_that_fails_too_is_still_survivable(self):
        """Reaching further does not mean raising. Bookkeeping that cannot be
        written anywhere is still logged and swallowed, because the alternative
        is that failing to record one Kommun's failure stops the next 44."""
        conn = proxy(FakeSessions(FakeConn(dies_after=0), FakeConn(dies_after=0)))

        NeonSyncRunsStore(conn).fail(RUN_ID, error="boom")

    def test_a_store_on_a_raw_connection_still_only_logs(self):
        """Nothing regressed for a store that was handed a plain psycopg
        connection: it cannot ask for a new session, so it degrades to what it
        did before rather than raising."""
        raw = FakeConn(dies_after=0)

        NeonSyncRunsStore(raw).fail(RUN_ID, error="boom")

        self.assertEqual(len(raw.statements), 1)

    def test_landing_the_raw_payload_is_still_not_re_issued(self):
        """The distinction the module is built on, restated against the retry:
        a landing the database refused raises on the first attempt and is never
        issued again, on this session or any other."""
        refuses = FakeConn(execute_error=RuntimeError("could not adapt payload"))
        sessions = FakeSessions(refuses)
        conn = proxy(sessions)

        with self.assertRaises(RuntimeError):
            NeonSyncRunsStore(conn).land_raw_payload(RUN_ID, MUNICIPALITY, {"items": []})

        self.assertEqual(len(refuses.statements), 1)
        self.assertEqual(len(sessions.opened), 1)


class ARunThatNeverFinished(unittest.TestCase):
    """A `running` row that outlives its job has to become detectable.

    Nothing distinguished "in progress" from "died three hours ago", so
    `norrkoping-581` is still `running` in production. The next run for the same
    Kommun is the thing that can tell the difference — it is here, so the
    previous one is not in progress — and `start` is where it says so.
    """

    def test_start_looks_for_this_kommuns_unfinished_runs_first(self):
        stale = "11111111-0000-4000-8000-000000000000"
        conn = FakeConn(
            [
                [{"id": stale, "started_at": "2026-09-10T08:57:42+00:00"}],
                [],  # the abandonment UPDATE
                [{"id": RUN_ID}],  # the new run
            ]
        )

        run_id = NeonSyncRunsStore(conn).start(MUNICIPALITY)

        looked, settled, opened = conn.statements
        self.assertIn("WHERE municipality_safe_name = %s AND status = %s", looked[0])
        self.assertEqual(looked[1], (MUNICIPALITY, RUNNING))
        self.assertIn("UPDATE sync_runs SET status = %s", settled[0])
        self.assertEqual(settled[1], (FAILED, NEVER_FINISHED_ERROR, stale, RUNNING))
        # Nobody knows when it died, so no time is recorded for it — `now()`
        # would be when it was noticed, and make the run read as a day long.
        self.assertNotIn("finished_at", settled[0])
        self.assertIn("INSERT INTO sync_runs", opened[0])
        self.assertEqual(run_id, RUN_ID)

    def test_the_settled_row_says_why_it_is_failed(self):
        """`sync_runs.status` is CHECK-constrained to three values, so a run
        that never finished is a failed one — and the error is the only place
        that can say it was worked out rather than reported, and why its
        `finished_at` is empty."""
        self.assertIn("never finished", NEVER_FINISHED_ERROR)
        self.assertIn("finished_at", NEVER_FINISHED_ERROR)
        self.assertIn("#109", NEVER_FINISHED_ERROR)
        self.assertTrue(truncate_error(NEVER_FINISHED_ERROR).strip())

    def test_a_kommun_with_nothing_left_over_settles_nothing(self):
        conn = FakeConn([[], [{"id": RUN_ID}]])

        NeonSyncRunsStore(conn).start(MUNICIPALITY)

        (looked, opened) = conn.statements
        self.assertIn("SELECT id, started_at FROM sync_runs", looked[0])
        self.assertIn("INSERT INTO sync_runs", opened[0])

    def test_settling_yesterdays_row_is_not_allowed_to_stop_todays_sync(self):
        """Bookkeeping about a previous run, so it is survivable twice over: the
        look-up is swallowed and the run still opens."""
        # The look-up never reaches the database, so the INSERT is the only
        # statement, and the only answer needed.
        conn = FakeConn([[{"id": RUN_ID}]])

        class LookupFails(NeonSyncRunsStore):
            def unfinished_runs(self, municipality_safe_name):
                raise RuntimeError("relation sync_runs does not exist")

        self.assertEqual(LookupFails(conn).start(MUNICIPALITY), RUN_ID)

    def test_the_memory_double_settles_them_the_same_way(self):
        """The job's tests run on `MemorySyncRunsStore`; a double that did not
        do this would let a test pass through a path production never takes."""
        store = MemorySyncRunsStore()
        died = store.start(MUNICIPALITY)  # a run whose job never came back

        self.assertEqual(store.unfinished_runs(MUNICIPALITY)[0]["id"], died)

        store.start(MUNICIPALITY)

        settled = store.runs[0]
        self.assertEqual(settled["status"], FAILED)
        self.assertEqual(settled["error"], NEVER_FINISHED_ERROR)
        self.assertEqual(
            [run["id"] for run in store.unfinished_runs(MUNICIPALITY)],
            [store.runs[1]["id"]],
        )

    def test_another_kommuns_open_run_is_left_alone(self):
        store = MemorySyncRunsStore()
        elsewhere = store.start("falun-2080")

        store.start(MUNICIPALITY)

        self.assertEqual(store.runs[int(elsewhere)]["status"], RUNNING)

class OpeningTheNewSessionFailsToo(unittest.TestCase):
    """REQUIRED 1 of the #110 review: `_survivable` must never raise.

    The reconnect it asks for opens a new session, and opening one can fail —
    most often in exactly the #109 case, because a compute Neon has just
    suspended is still cold-starting when the reconnect arrives. Each of the
    three callers would be hurt by that escaping: `succeed` would count a
    Kommun whose Förslag were all written as failed, `start` would not open
    today's run because yesterday's row could not be tidied, and `fail` would
    replace the Kommun's real error with a connect error.
    """

    @staticmethod
    def cold_start(*sessions):
        """A factory that hands out `sessions`, then refuses every later open."""
        queue = list(sessions)
        opened = []

        def open_connection():
            if not queue:
                raise operational_error("connection to server failed: compute is starting")
            opened.append(queue.pop(0))
            return opened[-1]

        open_connection.opened = opened
        return open_connection

    def test_succeed_does_not_raise_when_the_new_session_cannot_be_opened(self):
        conn = proxy(self.cold_start(FakeConn(dies_after=0)))

        NeonSyncRunsStore(conn).succeed(RUN_ID, rows_seen=3, rows_upserted=3)

    def test_fail_does_not_replace_the_kommuns_error_with_a_connect_error(self):
        """Through the job: the error that reaches `sync_each_municipality` is
        the one the Kommun died of, not the one its bookkeeping hit."""
        conn = proxy(self.cold_start(FakeConn(dies_after=0)))
        store = NeonSyncRunsStore(conn)
        real = RuntimeError("archived feed returned 503")

        with self.assertRaises(RuntimeError) as caught:
            try:
                raise real
            except Exception as error:
                store.fail(RUN_ID, error=error)
                raise

        self.assertIs(caught.exception, real)

    def test_the_first_statement_reaching_a_refused_connect_is_survivable_too(self):
        """The drop that happened *before* the write: the proxy's own reconnect
        ahead of the statement is what fails, not a re-issue. Same contract."""
        dead = FakeConn()
        conn = proxy(self.cold_start(dead))
        store = NeonSyncRunsStore(conn)
        with conn.cursor():
            pass
        dead.close()

        store.fail(RUN_ID, error="boom")
        store.succeed(RUN_ID, rows_seen=0, rows_upserted=0)

    def test_settling_yesterdays_row_survives_a_refused_connect(self):
        """`start` itself is not survivable — if the database cannot be reached
        at all there is nothing to isolate — but tidying the previous row is,
        and a compute that refuses once and then accepts must still get
        today's run opened."""
        stale = "11111111-0000-4000-8000-000000000000"
        dies_on_the_settle = FakeConn([[{"id": stale, "started_at": None}]], dies_after=1)
        healthy = FakeConn([[{"id": RUN_ID}]])
        attempts = []

        def refuses_once():
            attempts.append(None)
            if len(attempts) == 1:
                return dies_on_the_settle
            if len(attempts) == 2:
                raise operational_error("connection to server failed: compute is starting")
            return healthy

        run_id = NeonSyncRunsStore(proxy(refuses_once)).start(MUNICIPALITY)

        self.assertEqual(run_id, RUN_ID)
        self.assertIn("INSERT INTO sync_runs", healthy.statements[0][0])

    def test_a_real_psycopg_connect_refusal_is_survivable(self):
        """Not a double: `etl.infra.db.connect` against a port nothing listens
        on, so the refusal is libpq's own. No database needed — which is the
        point: this runs in CI."""
        dead = FakeConn()
        opened = []

        def open_connection():
            if not opened:
                opened.append(dead)
                return dead
            # Built from its parts, never inlined: a loopback port nothing
            # listens on, with no credentials at all.
            return connect(make_conninfo(host="127.0.0.1", port=1, dbname="none",
                                         user="sync", sslmode="disable"))

        conn = proxy(open_connection)
        with conn.cursor():
            pass
        dead.close()

        NeonSyncRunsStore(conn).fail(RUN_ID, error="archived feed returned 503")


class TheSessionsStateDecidesNotTheErrorsClass(unittest.TestCase):
    """REQUIRED 3 of the #110 review.

    In psycopg 3.3.5 the error a Neon suspend produces (`AdminShutdown`) and
    errors that mean nothing of the sort (`QueryCanceled`, `LockNotAvailable`,
    `DeadlockDetected`, `SerializationFailure`) are all `OperationalError`. Only
    the first leaves the connection closed; that is what decides.
    """

    def test_a_timeout_or_lock_on_a_healthy_session_is_not_re_issued(self):
        for refused in (
            psycopg.errors.QueryCanceled("canceling statement due to statement timeout"),
            psycopg.errors.LockNotAvailable("canceling statement due to lock timeout"),
            psycopg.errors.DeadlockDetected("deadlock detected"),
            psycopg.errors.SerializationFailure("could not serialize access"),
        ):
            with self.subTest(type(refused).__name__):
                self.assertIsInstance(refused, psycopg.OperationalError)
                healthy = FakeConn(execute_error=refused)
                sessions = FakeSessions(healthy)

                NeonSyncRunsStore(proxy(sessions)).fail(RUN_ID, error="boom")

                self.assertEqual(len(healthy.statements), 1)  # not re-issued
                self.assertEqual(sessions.opened, [healthy])  # not thrown away
                self.assertFalse(healthy.closed)

    def test_an_admin_shutdown_that_closed_the_session_is_re_issued(self):
        """The one that should be: the session is gone, as psycopg records it."""
        shut_down, healthy = FakeConn(dies_after=0), FakeConn()
        sessions = FakeSessions(shut_down, healthy)

        NeonSyncRunsStore(proxy(sessions)).fail(RUN_ID, error="boom")

        self.assertTrue(shut_down.closed)
        self.assertEqual(len(healthy.statements), 1)

if __name__ == "__main__":
    unittest.main()
