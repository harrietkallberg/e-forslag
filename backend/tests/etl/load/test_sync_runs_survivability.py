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
"""

import unittest

from fakes import FakeConn

from etl.load.sync_runs_store import NeonSyncRunsStore, truncate_error

MUNICIPALITY = "ljusdal-2161"
RUN_ID = "6a4c0a1e-0000-4000-8000-000000000000"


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


if __name__ == "__main__":
    unittest.main()
