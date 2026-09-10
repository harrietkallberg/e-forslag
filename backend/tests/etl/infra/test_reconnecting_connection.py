"""What `ReconnectingConnection` does when Neon takes the compute away.

The national sync of #109 walked 9 of 53 Kommuner and stopped: Neon suspended
the compute during a Kommun's archive walk, the write that came after the walk
died on a session that was no longer there, and every Kommun after it died on a
session psycopg had marked closed. Both halves of that are pinned here, and so
is the line the fix is not allowed to cross — a drop that lands *inside* a
transaction fails that Kommun rather than being retried onto a fresh session.

No database: what is under test is when a new session is opened and when it is
refused, which a connection factory handing out doubles states exactly. The
doubles have no libpq connection underneath, so the idle check is handed
`fake_ping`, which asks the double the same question over its cursor; the real
check, `session_answers`, is exercised against a real session — including one
that has stopped answering — in `test_bounded_session_check.py`.
"""

import unittest

from fakes import FakeClock as Clock, FakeConn, FakeSessions as Sessions, fake_ping

from etl.infra.db import ReconnectingConnection


def proxy(sessions, **kwargs):
    """A `ReconnectingConnection` over doubles, with the double's own ping."""
    kwargs.setdefault("clock", Clock())
    return ReconnectingConnection(sessions, ping=fake_ping, **kwargs)


def run_statement(conn, sql="SELECT 1 FROM proposals"):
    with conn.cursor() as cur:
        cur.execute(sql, ())


class ReconnectOnUse(unittest.TestCase):
    """Deliverable 1: an operation on a dead session gets a live one first."""

    def test_the_first_operation_opens_a_session(self):
        sessions = Sessions()
        conn = proxy(sessions)

        self.assertEqual(sessions.opened, [])
        run_statement(conn)
        self.assertEqual(len(sessions.opened), 1)

    def test_an_operation_on_a_closed_session_opens_a_new_one(self):
        """Motala and Högsby: "the connection is closed", once per Kommun, for
        every Kommun after the one that died."""
        dead, healthy = FakeConn(), FakeConn()
        sessions = Sessions(dead, healthy)
        conn = proxy(sessions)

        run_statement(conn)
        dead.close()

        run_statement(conn, "SELECT 2")

        self.assertEqual(sessions.opened, [dead, healthy])
        self.assertEqual(healthy.statements, [("SELECT 2", ())])

    def test_a_session_that_answers_is_kept(self):
        """The proxy is not a connection-per-statement: an operation on a live
        session opens nothing and spends no extra round trip."""
        healthy = FakeConn()
        sessions = Sessions(healthy)
        conn = proxy(sessions)

        for _ in range(3):
            run_statement(conn)

        self.assertEqual(len(sessions.opened), 1)
        self.assertEqual(len(healthy.statements), 3)


class TheIdleWindowInsideAKommun(unittest.TestCase):
    """Norrköping: the session was gone but nothing had noticed yet.

    A suspended compute leaves a connection that still reports itself open, so
    `closed` says nothing — only a statement finds out. The point of the check
    is that the statement which finds out is a `SELECT 1` rather than the write
    the Kommun was about to make.
    """

    def test_a_session_that_did_not_survive_the_walk_is_replaced_before_the_write(self):
        suspended, healthy = FakeConn(dies_after=1), FakeConn()
        sessions = Sessions(suspended, healthy)
        clock = Clock()
        conn = proxy(sessions, idle_check_seconds=30, clock=clock)

        run_statement(conn, "SELECT state")  # the state read, before the walk
        clock.idle(348)  # Falun's walk, in seconds

        run_statement(conn, "INSERT INTO sync_raw_payloads")

        # The dead session spent its last breath on the check, not on the write.
        self.assertEqual(
            suspended.statements, [("SELECT state", ()), ("SELECT 1", ())]
        )
        self.assertEqual(
            healthy.statements, [("INSERT INTO sync_raw_payloads", ())]
        )

    def test_a_short_gap_between_statements_costs_no_round_trip(self):
        healthy = FakeConn()
        conn = proxy(Sessions(healthy), idle_check_seconds=30)

        run_statement(conn, "SELECT a")
        run_statement(conn, "SELECT b")

        self.assertEqual(healthy.statements, [("SELECT a", ()), ("SELECT b", ())])

    def test_a_session_that_survived_the_walk_is_kept(self):
        healthy = FakeConn()
        sessions = Sessions(healthy)
        clock = Clock()
        conn = proxy(sessions, idle_check_seconds=30, clock=clock)

        run_statement(conn, "SELECT a")
        clock.idle(600)
        run_statement(conn, "SELECT b")

        self.assertEqual(len(sessions.opened), 1)
        self.assertEqual(
            healthy.statements,
            [("SELECT a", ()), ("SELECT 1", ()), ("SELECT b", ())],
        )


class NothingReconnectsInsideATransaction(unittest.TestCase):
    """The constraint the fix must not cross.

    `proposals_store` writes one Förslag across `proposals` and
    `proposal_enrichment` in one transaction on purpose (ADR 0008). Resuming
    that on a session that never saw its `BEGIN` would commit half a Kommun and
    call it a success — worse than the drop. A drop there is this Kommun's
    failure, and `sync_each_municipality` moves to the next Kommun.
    """

    def test_a_drop_mid_transaction_is_raised_rather_than_retried(self):
        dies_mid_write = FakeConn(dies_after=2)  # BEGIN, first row, then gone
        sessions = Sessions(dies_mid_write, FakeConn())
        conn = proxy(sessions)

        with self.assertRaises(Exception) as caught:
            with conn.transaction():
                run_statement(conn, "INSERT INTO proposals")
                run_statement(conn, "INSERT INTO proposal_enrichment")

        self.assertIn("closed", str(caught.exception))
        # No second session was opened to finish the write on.
        self.assertEqual(sessions.opened, [dies_mid_write])

    def test_the_idle_check_does_not_run_inside_a_transaction(self):
        healthy = FakeConn()
        clock = Clock()
        conn = proxy(Sessions(healthy), idle_check_seconds=30, clock=clock)

        with conn.transaction():
            run_statement(conn, "INSERT INTO proposals")
            clock.idle(600)
            run_statement(conn, "INSERT INTO proposal_enrichment")

        self.assertNotIn(("SELECT 1", ()), healthy.statements)

    def test_reconnect_refuses_while_a_transaction_is_open(self):
        sessions = Sessions()
        conn = proxy(sessions)

        with conn.transaction():
            self.assertFalse(conn.reconnect())

        self.assertEqual(len(sessions.opened), 1)
        self.assertTrue(conn.reconnect())

    def test_a_transaction_after_a_drop_starts_on_a_live_session(self):
        """The refusal is about a transaction already open, not about ever
        writing again: the next Kommun's transaction gets a live session."""
        dead, healthy = FakeConn(), FakeConn()
        conn = proxy(Sessions(dead, healthy))

        run_statement(conn)
        dead.close()
        with conn.transaction():
            run_statement(conn, "INSERT INTO proposals")

        self.assertEqual(
            healthy.statements,
            [("BEGIN", ()), ("INSERT INTO proposals", ()), ("COMMIT", ())],
        )


class StatementsAreNeverRetried(unittest.TestCase):
    """The proxy reconnects *ahead* of an operation and never re-issues one."""

    def test_a_statement_the_database_refused_fails_once_and_stays_failed(self):
        refuses = FakeConn(execute_error=RuntimeError("violates check constraint"))
        sessions = Sessions(refuses)
        conn = proxy(sessions)

        with self.assertRaises(RuntimeError):
            run_statement(conn, "INSERT INTO sync_runs")

        self.assertEqual(len(refuses.statements), 1)
        self.assertEqual(len(sessions.opened), 1)

    def test_a_statement_that_dies_on_the_wire_is_not_re_issued_either(self):
        """Reconnecting is what the *next* operation gets, not what this one is
        rescued with: this statement's outcome is unknown and re-issuing it
        would be exactly the silent retry the fix must not introduce."""
        dies = FakeConn(dies_after=0)
        sessions = Sessions(dies, FakeConn())
        conn = proxy(sessions)

        with self.assertRaises(Exception):
            run_statement(conn, "INSERT INTO proposals")

        self.assertEqual(dies.statements, [("INSERT INTO proposals", ())])
        self.assertEqual(sessions.opened, [dies])


class ASessionStartsFresh(unittest.TestCase):
    """A reconnect is a new session; the old one is closed, not kept alongside.

    Production carries no session state across it — the ETL runs on the pooled
    endpoint, where PgBouncer's transaction mode forbids any — and a caller that
    needs some puts it in the factory, which runs for every session.
    """

    def test_a_reconnect_closes_the_old_session_rather_than_adding_one(self):
        old, new = FakeConn(), FakeConn()
        conn = proxy(Sessions(old, new))

        run_statement(conn)
        self.assertTrue(conn.reconnect())
        run_statement(conn, "SELECT 2")

        self.assertTrue(old.closed)
        self.assertEqual(new.statements, [("SELECT 2", ())])

    def test_closing_the_proxy_closes_the_session(self):
        healthy = FakeConn()
        with proxy(Sessions(healthy)) as conn:
            run_statement(conn)
        self.assertTrue(healthy.closed)
        self.assertTrue(conn.closed)


class OpeningASessionCanFail(unittest.TestCase):
    """A compute that has just been suspended is often still cold-starting.

    The proxy does not swallow that — only the caller knows whether the work
    it was about to do is survivable — but it must not leave itself holding the
    dead session either, so the next operation tries again.
    """

    def test_a_refused_connect_propagates_and_the_next_operation_tries_again(self):
        dead, healthy = FakeConn(), FakeConn()
        attempts = []

        def cold_start():
            attempts.append(len(attempts))
            if len(attempts) == 2:  # the reconnect right after the suspend
                raise ConnectionRefusedError("compute is starting")
            return dead if len(attempts) == 1 else healthy

        conn = proxy(cold_start)
        run_statement(conn)
        dead.close()

        with self.assertRaises(ConnectionRefusedError):
            run_statement(conn)
        self.assertTrue(conn.closed)

        run_statement(conn, "SELECT 2")
        self.assertEqual(healthy.statements, [("SELECT 2", ())])


if __name__ == "__main__":
    unittest.main()
