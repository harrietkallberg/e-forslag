"""The sync's bookkeeping: a run row per Kommun, and the raw feed landed first.

Two guarantees live here, and they are the reasons the tables exist:

* **Per-Kommun isolation.** The daily job walks 53 Kommuner. One broken feed
  records its own failure and the run carries on — the failure is *in the
  database*, not only in a log line nobody reads.
* **Raw first, transform second.** The payload is landed before anything
  normalizes it, and the transform then consumes what was landed, so re-running
  the transform over the stored row reproduces the same result without a second
  fetch. ADR 0007 records that we do not know whether an archived feed still
  serves what it served yesterday, which is what makes a re-fetch not a fallback.
"""

import unittest

from fakes import FakeConn, FakeObjectStore

from etl.load.amnen_store import MemoryAmnenStore
from etl.load.proposals_store import MemoryProposalsStore
from etl.load.sync_runs_store import FAILED, RUNNING, SUCCEEDED, MemorySyncRunsStore
from jobs.sync_proposals import (
    DIRECT_TO_DATABASE,
    RawFetch,
    sync_each_municipality,
    sync_one_municipality,
)

MUNICIPALITY = {
    "safe_name": "ljusdal-2161",
    "proper_name": "Ljusdal",
    "base_url": "https://sjalvservice.example.se/forslag",
}

# fetch_municipality_context asks for the threshold, then the mappings.
def context_answers(mappings=()):
    return [[{"voting_threshold": 50}], list(mappings)]


def feed_item(matter_id, *, voting_active=True, **extra):
    return {
        "proposal_id": matter_id,
        "title": f"Förslag {matter_id}",
        "voting_active": voting_active,
        **extra,
    }


class SyncOneMunicipality(unittest.TestCase):
    def run_sync(self, raw, *, store=None, mappings=(), fail_with=None):
        self.sync_runs = MemorySyncRunsStore()
        self.proposals = store if store is not None else MemoryProposalsStore()
        self.storage = FakeObjectStore()

        def fetch(municipality, **_kwargs):
            if fail_with is not None:
                raise fail_with
            return raw

        return sync_one_municipality(
            MUNICIPALITY,
            conn=FakeConn(context_answers(mappings)),
            proposals_store=self.proposals,
            amnen_store=MemoryAmnenStore(),
            sync_runs=self.sync_runs,
            storage=self.storage,
            write_target=DIRECT_TO_DATABASE,
            goteborg_api_key=None,
            strict=False,
            fetch=fetch,
        )

    def test_a_successful_sync_records_what_it_saw_and_what_it_wrote(self):
        self.run_sync(
            RawFetch(
                items=[feed_item("1"), feed_item("2", voting_active=False)],
                active_matter_ids=frozenset({"1"}),
                archived_matter_ids=frozenset({"2"}),
                orphan_stamp_allowed=True,
            )
        )

        (run,) = self.sync_runs.runs
        self.assertEqual(run["municipality_safe_name"], "ljusdal-2161")
        self.assertEqual(run["status"], SUCCEEDED)
        self.assertEqual(run["rows_seen"], 2)
        self.assertEqual(run["rows_upserted"], 2)
        self.assertIsNone(run["error"])

    def test_the_raw_payload_is_landed_before_the_transform_runs(self):
        self.run_sync(
            RawFetch(
                items=[feed_item("1")],
                active_matter_ids=frozenset({"1"}),
                archived_matter_ids=frozenset(),
                orphan_stamp_allowed=True,
            )
        )

        landed = self.sync_runs.raw_payloads["ljusdal-2161"]
        self.assertEqual(landed["payload"]["items"], [feed_item("1")])
        self.assertEqual(landed["payload"]["active_matter_ids"], ["1"])
        self.assertIs(landed["payload"]["orphan_stamp_allowed"], True)
        # Landed against the run that fetched it, so a payload can always be
        # traced to the attempt that produced it.
        self.assertEqual(landed["sync_run_id"], self.sync_runs.runs[0]["id"])

    def test_a_landed_payload_is_enough_to_re_run_the_transform(self):
        raw = RawFetch(
            items=[feed_item("1", raw_decision="Bifallen", voting_active=False)],
            active_matter_ids=frozenset(),
            archived_matter_ids=frozenset({"1"}),
            orphan_stamp_allowed=False,
        )
        self.run_sync(raw)

        landed = self.sync_runs.raw_payloads["ljusdal-2161"]["payload"]
        self.assertEqual(RawFetch.from_payload(landed), raw)

    def test_a_feed_item_with_no_matter_id_is_seen_but_not_written(self):
        """The natural key is (safe_name, matter_id); an empty one would make
        every such item collide on a single junk row."""
        self.run_sync(
            RawFetch(
                items=[feed_item("1"), {"title": "Nameless", "voting_active": True}],
                active_matter_ids=frozenset({"1"}),
                archived_matter_ids=frozenset(),
                orphan_stamp_allowed=True,
            )
        )

        (run,) = self.sync_runs.runs
        self.assertEqual(run["rows_seen"], 2)
        self.assertEqual(run["rows_upserted"], 1)
        self.assertIsNone(self.proposals.get("ljusdal-2161", ""))

    def test_a_broken_feed_records_a_failed_run_and_re_raises_for_the_caller(self):
        with self.assertRaises(RuntimeError):
            self.run_sync(None, fail_with=RuntimeError("archived feed returned 503"))

        (run,) = self.sync_runs.runs
        self.assertEqual(run["status"], FAILED)
        self.assertIn("503", run["error"])
        # Re-raising is what lets `main` count the failure and keep going; the
        # row is what makes the failure visible after the job has exited.

    def test_a_failure_that_carries_no_message_still_records_one(self):
        """`sync_runs.error` is NOT NULL for a failed row: a failure that cannot
        say why is indistinguishable from a Kommun with no Förslag."""
        with self.assertRaises(KeyError):
            self.run_sync(None, fail_with=KeyError())

        (run,) = self.sync_runs.runs
        self.assertEqual(run["status"], FAILED)
        self.assertTrue(run["error"])

    def test_a_run_is_open_before_the_fetch_so_a_killed_job_leaves_evidence(self):
        captured = []

        class WatchfulStore(MemorySyncRunsStore):
            def land_raw_payload(self, run_id, municipality_safe_name, payload):
                captured.append(dict(self.runs[int(run_id)]))
                super().land_raw_payload(run_id, municipality_safe_name, payload)

        self.sync_runs = WatchfulStore()
        self.proposals = MemoryProposalsStore()
        sync_one_municipality(
            MUNICIPALITY,
            conn=FakeConn(context_answers()),
            proposals_store=self.proposals,
            amnen_store=MemoryAmnenStore(),
            sync_runs=self.sync_runs,
            storage=FakeObjectStore(),
            write_target=DIRECT_TO_DATABASE,
            goteborg_api_key=None,
            strict=False,
            fetch=lambda municipality, **_: RawFetch([], frozenset(), frozenset(), True),
        )

        self.assertEqual(captured[0]["status"], RUNNING)
        self.assertFalse(captured[0]["finished"])

    def test_a_landing_that_fails_writes_nothing_to_proposals(self):
        """Raw first, transform second, as a guarantee rather than an ordering.

        `land_raw_payload` raises rather than swallowing (see
        `etl.load.sync_runs_store`), so a Kommun whose fetch the database would
        not take gets no upsert and no reconcile — not even the delisting a
        successful run would have made. Without this the transform would run on
        and `proposals` would be written from a payload nothing stored, which is
        the silent loss of exactly the evidence ADR 0007's verification reads.
        """

        class LandingFailsStore(MemorySyncRunsStore):
            def land_raw_payload(self, run_id, municipality_safe_name, payload):
                raise RuntimeError("could not adapt payload to JSONB")

        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "leftover",
                    "voting_active": True,
                }
            ]
        )
        self.sync_runs = LandingFailsStore()
        self.proposals = store
        with self.assertRaises(RuntimeError):
            sync_one_municipality(
                MUNICIPALITY,
                conn=FakeConn(context_answers()),
                proposals_store=store,
                amnen_store=MemoryAmnenStore(),
                sync_runs=self.sync_runs,
                storage=FakeObjectStore(),
                write_target=DIRECT_TO_DATABASE,
                goteborg_api_key=None,
                strict=False,
                fetch=lambda municipality, **_: RawFetch(
                    items=[feed_item("1")],
                    active_matter_ids=frozenset({"1"}),
                    archived_matter_ids=frozenset(),
                    orphan_stamp_allowed=True,
                ),
            )

        # Nothing from the feed was written...
        self.assertIsNone(store.get("ljusdal-2161", "1"))
        # ...and reconcile did not run either: the leftover a successful run
        # would have deactivated and delisted is exactly as it was.
        leftover = store.get("ljusdal-2161", "leftover")
        self.assertTrue(leftover["voting_active"])
        self.assertIsNone(leftover.get("delisted_at"))
        # The Kommun's failure is in the database, not only in a log line.
        (run,) = self.sync_runs.runs
        self.assertEqual(run["status"], FAILED)
        self.assertIn("JSONB", run["error"])

    def test_an_empty_feed_still_runs_reconcile(self):
        """A Kommun that publishes nothing is not a Kommun that failed: its
        leftovers still have to leave Aktivt (ADR 0002)."""
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "leftover",
                    "voting_active": True,
                }
            ]
        )
        self.run_sync(
            RawFetch([], frozenset(), frozenset(), True),
            store=store,
        )

        leftover = store.get("ljusdal-2161", "leftover")
        self.assertFalse(leftover["voting_active"])
        self.assertIsNotNone(leftover["delisted_at"])
        self.assertEqual(self.sync_runs.runs[0]["status"], SUCCEEDED)


class PerKommunIsolation(unittest.TestCase):
    """`sync_each_municipality` — the loop that turns a re-raise into "next Kommun".

    `sync_one_municipality` records a failed run and re-raises, which is only
    worth anything because something catches it and keeps walking. That
    something is this loop, and the phase-2 spec's whole reason for `sync_runs`
    is what it does: "one broken feed must not fail the whole run."
    """

    KOMMUNER = [
        {"safe_name": "hogsby-821", "proper_name": "Högsby"},
        {"safe_name": "vingaker-428", "proper_name": "Vingåker"},
        {"safe_name": "sorsele-2422", "proper_name": "Sorsele"},
    ]

    def test_a_kommun_that_throws_leaves_the_next_one_syncing(self):
        visited = []

        def sync_one(municipality):
            visited.append(municipality["safe_name"])
            if municipality["safe_name"] == "vingaker-428":
                raise RuntimeError("archived feed returned 503")
            return 7

        total_rows, failures = sync_each_municipality(self.KOMMUNER, sync_one)

        # Kommun 3 was reached, which is the point of the whole arrangement.
        self.assertEqual(
            visited, ["hogsby-821", "vingaker-428", "sorsele-2422"]
        )
        self.assertEqual(failures, 1)
        # The broken Kommun contributes nothing to the total; the others do.
        self.assertEqual(total_rows, 14)

    def test_every_kommun_failing_still_walks_all_of_them(self):
        def sync_one(municipality):
            raise RuntimeError("boom")

        total_rows, failures = sync_each_municipality(self.KOMMUNER, sync_one)

        self.assertEqual(failures, 3)
        self.assertEqual(total_rows, 0)

    def test_a_clean_run_reports_no_failures(self):
        total_rows, failures = sync_each_municipality(self.KOMMUNER, lambda _m: 2)

        self.assertEqual((total_rows, failures), (6, 0))

    def test_a_kommun_with_no_rows_is_not_a_failure(self):
        """A Kommun that publishes nothing still had its reconcile applied; it
        must not be counted with the Kommuner that broke."""
        total_rows, failures = sync_each_municipality(self.KOMMUNER, lambda _m: 0)

        self.assertEqual((total_rows, failures), (0, 0))

    def test_a_kommun_row_with_no_proper_name_still_gets_reported(self):
        """`proper_name` is nullable on `municipalities`; the loop must not
        raise while formatting a progress line."""
        total_rows, failures = sync_each_municipality(
            [{"safe_name": "ovanaker-2121"}], lambda _m: 1
        )

        self.assertEqual((total_rows, failures), (1, 0))


if __name__ == "__main__":
    unittest.main()
