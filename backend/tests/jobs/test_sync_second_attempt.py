"""A Kommun that failed gets one more try at the end of the run (#113).

On 2026-09-11 Sundsvall's host refused one connection at 09:24 and was back
well before the run ended twenty minutes later, but nothing asked it again, so
it cost a whole day. The fetch now retries a transient failure itself; this is
the second, coarser net under that one, for a host that stayed away for longer
than the fetch's own backoff.

What has to hold:

* **only the Kommuner that failed are run again**, once each, in the order
  they failed, and only after every other Kommun has had its turn;
* **each attempt is its own `sync_runs` row.** The failed first attempt stays
  in the history as a failure, rather than being overwritten by a success that
  would make the blip invisible;
* **the job exits non-zero only for a Kommun still failing after its second
  attempt**, and says how many recovered and how many did not;
* **isolation holds on the second pass too**: one Kommun throwing again does
  not stop the next one's second attempt.
"""

from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from functools import partial
from io import StringIO

import requests
from fakes import FakeConn, FakeObjectStore

from etl.load.amnen_store import MemoryAmnenStore
from etl.load.proposals_store import MemoryProposalsStore
from etl.load.sync_runs_store import FAILED, SUCCEEDED, MemorySyncRunsStore
from jobs.sync_proposals import (
    DIRECT_TO_DATABASE,
    RawFetch,
    SyncOutcome,
    report_outcome,
    sync_one_municipality,
    sync_with_a_second_attempt,
)

KOMMUNER = [
    {"safe_name": "harnosand-2280", "proper_name": "Härnösand"},
    {"safe_name": "sundsvall-2281", "proper_name": "Sundsvall"},
    {"safe_name": "solleftea-2283", "proper_name": "Sollefteå"},
    {"safe_name": "ange-2260", "proper_name": "Ånge"},
]


class Flaky:
    """A `sync_one` whose named Kommuner fail a set number of times first.

    `Flaky({"sundsvall-2281": 1})` is the 2026-09-11 incident: Sundsvall fails
    on its first attempt and syncs on its second. Every call is recorded, so a
    test can say which Kommuner were attempted and in what order.
    """

    def __init__(self, failures_before_success=None, *, rows=5):
        self.remaining = dict(failures_before_success or {})
        self.rows = rows
        self.calls: list[str] = []

    def __call__(self, municipality):
        safe_name = municipality["safe_name"]
        self.calls.append(safe_name)
        if self.remaining.get(safe_name, 0) > 0:
            self.remaining[safe_name] -= 1
            raise requests.ConnectionError("[Errno 111] Connection refused")
        return self.rows


ALWAYS = 99


class OnlyTheFailedKommunerAreRunAgain(unittest.TestCase):
    def test_a_clean_run_runs_every_kommun_exactly_once(self):
        sync_one = Flaky()

        outcome = sync_with_a_second_attempt(KOMMUNER, sync_one)

        self.assertEqual(sync_one.calls, [k["safe_name"] for k in KOMMUNER])
        self.assertEqual(outcome, SyncOutcome(total_rows=20, recovered=(), still_failing=()))

    def test_the_second_attempt_comes_after_the_whole_first_pass(self):
        sync_one = Flaky({"sundsvall-2281": 1, "ange-2260": 1})

        sync_with_a_second_attempt(KOMMUNER, sync_one)

        self.assertEqual(
            sync_one.calls,
            [
                "harnosand-2280",
                "sundsvall-2281",
                "solleftea-2283",
                "ange-2260",
                # The second pass: only the two that failed, in the order they did.
                "sundsvall-2281",
                "ange-2260",
            ],
        )

    def test_a_kommun_that_recovers_counts_its_rows_and_is_reported_recovered(self):
        sync_one = Flaky({"sundsvall-2281": 1})

        outcome = sync_with_a_second_attempt(KOMMUNER, sync_one)

        self.assertEqual(outcome.total_rows, 20)
        self.assertEqual(outcome.recovered, ("sundsvall-2281",))
        self.assertEqual(outcome.still_failing, ())

    def test_there_is_exactly_one_second_attempt(self):
        """Bounded: a Kommun that fails twice is left failing, not retried
        until it gives in."""
        sync_one = Flaky({"sundsvall-2281": ALWAYS})

        outcome = sync_with_a_second_attempt(KOMMUNER, sync_one)

        self.assertEqual(sync_one.calls.count("sundsvall-2281"), 2)
        self.assertEqual(outcome.still_failing, ("sundsvall-2281",))
        self.assertEqual(outcome.recovered, ())

    def test_one_kommun_failing_again_does_not_stop_the_next_ones_second_attempt(self):
        """The isolation contract, on the second pass as on the first."""
        sync_one = Flaky({"sundsvall-2281": ALWAYS, "ange-2260": 1})

        outcome = sync_with_a_second_attempt(KOMMUNER, sync_one)

        self.assertEqual(sync_one.calls[-2:], ["sundsvall-2281", "ange-2260"])
        self.assertEqual(outcome.recovered, ("ange-2260",))
        self.assertEqual(outcome.still_failing, ("sundsvall-2281",))
        self.assertEqual(outcome.total_rows, 15)

    def test_a_single_kommun_manual_run_gets_its_second_attempt_too(self):
        sync_one = Flaky({"ange-2260": 1})

        outcome = sync_with_a_second_attempt([KOMMUNER[3]], sync_one)

        self.assertEqual(sync_one.calls, ["ange-2260", "ange-2260"])
        self.assertEqual(outcome.recovered, ("ange-2260",))


class EachAttemptIsItsOwnSyncRunsRow(unittest.TestCase):
    """Through the real `sync_one_municipality`, as `main` wires it, so the rows
    asserted on are the ones the job would write."""

    def sync(self, fetch):
        self.sync_runs = MemorySyncRunsStore()
        # fetch_municipality_context asks for the threshold, then the mappings,
        # once per attempt: six attempts at most in these tests.
        conn = FakeConn([[{"voting_threshold": 50}], []] * 6)
        sync_one = partial(
            sync_one_municipality,
            conn=conn,
            proposals_store=MemoryProposalsStore(),
            amnen_store=MemoryAmnenStore(),
            sync_runs=self.sync_runs,
            storage=FakeObjectStore(),
            write_target=DIRECT_TO_DATABASE,
            goteborg_api_key=None,
            strict=False,
            fetch=fetch,
        )
        return sync_with_a_second_attempt(KOMMUNER, sync_one)

    @staticmethod
    def portal(failures_before_success):
        remaining = dict(failures_before_success)

        def fetch(municipality, **_kwargs):
            safe_name = municipality["safe_name"]
            if remaining.get(safe_name, 0) > 0:
                remaining[safe_name] -= 1
                raise requests.ConnectionError("[Errno 111] Connection refused")
            return RawFetch(
                items=[{"proposal_id": "1", "title": "Förslag", "voting_active": True}],
                active_matter_ids=frozenset({"1"}),
                archived_matter_ids=frozenset(),
                orphan_stamp_allowed=True,
            )

        return fetch

    def rows(self):
        return [(run["municipality_safe_name"], run["status"]) for run in self.sync_runs.runs]

    def test_the_failed_first_attempt_stays_in_the_history(self):
        outcome = self.sync(self.portal({"sundsvall-2281": 1}))

        self.assertEqual(
            self.rows(),
            [
                ("harnosand-2280", SUCCEEDED),
                ("sundsvall-2281", FAILED),
                ("solleftea-2283", SUCCEEDED),
                ("ange-2260", SUCCEEDED),
                ("sundsvall-2281", SUCCEEDED),
            ],
        )
        first, second = [r for r in self.sync_runs.runs if r["municipality_safe_name"] == "sundsvall-2281"]
        self.assertNotEqual(first["id"], second["id"])
        self.assertIn("Connection refused", first["error"])
        self.assertIsNone(second["error"])
        self.assertEqual(outcome.recovered, ("sundsvall-2281",))

    def test_a_kommun_that_fails_twice_leaves_two_failed_rows(self):
        outcome = self.sync(self.portal({"ange-2260": ALWAYS}))

        self.assertEqual(
            [status for name, status in self.rows() if name == "ange-2260"],
            [FAILED, FAILED],
        )
        self.assertEqual(outcome.still_failing, ("ange-2260",))

    def test_a_kommun_that_succeeded_is_not_given_a_second_row(self):
        self.sync(self.portal({"sundsvall-2281": 1}))

        names = [name for name, _status in self.rows()]
        self.assertEqual(names.count("harnosand-2280"), 1)
        self.assertEqual(names.count("solleftea-2283"), 1)


class TheExitCodeReadsTheSecondAttempt(unittest.TestCase):
    def test_every_kommun_recovering_exits_cleanly(self):
        outcome = sync_with_a_second_attempt(KOMMUNER, Flaky({"sundsvall-2281": 1, "ange-2260": 1}))

        with self.assertLogs("jobs.sync_proposals", level="INFO") as logs:
            report_outcome(outcome)  # no SystemExit

        final = logs.output[-1]
        self.assertIn("recovered on a second attempt: 2", final)
        self.assertIn("still failing: 0", final)

    def test_a_kommun_still_failing_after_its_second_attempt_exits_non_zero(self):
        outcome = sync_with_a_second_attempt(
            KOMMUNER, Flaky({"sundsvall-2281": 1, "ange-2260": ALWAYS})
        )

        with self.assertLogs("jobs.sync_proposals", level="INFO") as logs:
            with self.assertRaises(SystemExit) as raised:
                report_outcome(outcome)

        # A string code is how `main` has always exited: Python prints it and
        # the process status is 1.
        self.assertIsInstance(raised.exception.code, str)
        self.assertTrue(raised.exception.code)
        self.assertIn("1 municipalities failed to sync", raised.exception.code)
        self.assertIn("ange-2260", raised.exception.code)
        self.assertIn("1 recovered", raised.exception.code)
        final = logs.output[-1]
        self.assertIn("recovered on a second attempt: 1", final)
        self.assertIn("still failing: 1", final)

    def test_a_clean_run_exits_cleanly(self):
        with self.assertLogs("jobs.sync_proposals", level="INFO"):
            report_outcome(sync_with_a_second_attempt(KOMMUNER, Flaky()))


class TheSecondAttemptIsAnnouncedByName(unittest.TestCase):
    """The progress lines are for a person, so they use the names around them.

    `SyncOutcome` and the exit message keep safe_names, because those are for
    machines and grep. The line that opens the second pass sits among
    per-Kommun lines that say "Sundsvall", so it says "Sundsvall" too.
    """

    @staticmethod
    def second_attempt_line(municipalities, sync_one) -> str:
        printed = StringIO()
        with redirect_stdout(printed):
            sync_with_a_second_attempt(municipalities, sync_one)
        (line,) = [
            line for line in printed.getvalue().splitlines()
            if line.startswith("Second attempt")
        ]
        return line

    def test_the_failed_kommuner_are_listed_by_proper_name(self):
        line = self.second_attempt_line(
            KOMMUNER, Flaky({"sundsvall-2281": 1, "ange-2260": 1})
        )

        self.assertEqual(line, "Second attempt for 2 that failed: Sundsvall, Ånge")

    def test_a_kommun_with_no_proper_name_falls_back_the_same_way(self):
        """`proper_name` is nullable; the fallback is the one the loop uses."""
        line = self.second_attempt_line(
            [{"safe_name": "ovanaker-2121", "name": "Ovanåker"}, {"safe_name": "ljusdal-2161"}],
            Flaky({"ovanaker-2121": 1, "ljusdal-2161": 1}),
        )

        self.assertEqual(line, "Second attempt for 2 that failed: Ovanåker, ljusdal-2161")


if __name__ == "__main__":
    unittest.main()
