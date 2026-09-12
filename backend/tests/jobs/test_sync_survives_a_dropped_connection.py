"""Issue #109 through the sync's own run loop, not just its bookkeeping store.

The national sync of #109 walked 9 of 53 Kommuner and stopped: Neon suspended
the compute during Norrköping's archive walk, Norrköping died on a broken
session, its failure could not be written, and every Kommun after it died on a
closed one. `sync_runs` was left with 8 `succeeded`, one `running` forever, and
no `failed` row at all.

These tests run `sync_each_municipality` over `sync_one_municipality` with the
real Neon stores, exactly as `main` wires them, and take the session away in the
middle of one Kommun's walk. The only thing injected is the fetch — there is no
portal behind a test — and it is the fetch that plays the walk: minutes of HTTP
during which the database sees nothing.

Three endpoints of the same story:

* `OnTheDirectEndpoint` — a throwaway schema; the drop is `pg_terminate_backend`,
  which is what a suspend does to a backend. Includes the old behaviour, the
  drop landing on the write, and a walk longer than the real default idle check.
* `OnThePooledEndpoint` — the path the workflow actually runs on. Neon's pooler
  refuses a startup `search_path`, so a throwaway schema cannot be used there,
  and PgBouncer absorbs a killed server backend (shown below), so
  `pg_terminate_backend` is not a drop on this path. What is pinned without
  writing anything: the proxy and its bounded check work through PgBouncer.
* `ThroughARealSuspend` — opt-in, about six minutes: the pooled endpoint, the
  real run loop, and a walk that outlasts Neon's scale-to-zero, with an
  untouched connection held alongside as the control that proves the compute
  really went away. Set `SYNC_SUSPEND_PROOF=1` to run it; it writes three
  synthetic Kommuner to the dev branch's real tables and removes them after.

Everything here skips without the dev-branch credentials, which is the case in
CI; what CI can say is said by the store and proxy tests that use doubles.
"""

from __future__ import annotations

import os
import time
import unittest
from functools import partial

import psycopg
from psycopg.rows import dict_row

from fakes import FakeObjectStore
from neon_test_schema import (
    DATABASE_URL,
    connect_to_temporary_schema,
    drop_schema,
    needs_database,
    needs_neon,
    require_dev_branch,
)

from etl.infra.db import (
    IDLE_CHECK_SECONDS,
    ReconnectingConnection,
    connect,
    load_env,
    reconnecting,
    session_answers,
)
from etl.extract.url_fetch import fetch_municipality_for_sync
from etl.load.amnen_store import NeonAmnenStore
from etl.load.proposals_store import NeonProposalsStore
from etl.load.sync_runs_store import FAILED, RUNNING, SUCCEEDED, NeonSyncRunsStore
from jobs.sync_proposals import (
    DIRECT_TO_DATABASE,
    RawFetch,
    sync_each_municipality,
    sync_one_municipality,
)

load_env()
POOLED_URL = os.environ.get("DATABASE_URL") or ""
HAS_POOLED = "-pooler" in POOLED_URL and bool(DATABASE_URL)
SUSPEND_PROOF = (os.environ.get("SYNC_SUSPEND_PROOF") or "").strip() == "1"

# Neon's scale-to-zero is five minutes on this plan; this clears it with margin.
SUSPEND_WALK_SECONDS = 345


def feed(safe_name: str, count: int = 2) -> RawFetch:
    """A small active feed for one Kommun, in the provider's shape."""
    ids = [f"{safe_name}-{n}" for n in range(1, count + 1)]
    return RawFetch(
        items=[
            {"proposal_id": matter_id, "title": f"Förslag {matter_id}", "voting_active": True}
            for matter_id in ids
        ],
        active_matter_ids=frozenset(ids),
        archived_matter_ids=frozenset(),
        orphan_stamp_allowed=True,
    )


def run_the_sync(conn, kommuner, *, walk):
    """`main`'s loop, over `conn`: real stores, real isolation, injected fetch.

    `walk(safe_name)` runs inside each Kommun's fetch — between the state read
    and the landing — which is exactly where the idle window is.
    """

    def fetch(municipality, **_kwargs):
        walk(municipality["safe_name"])
        return feed(municipality["safe_name"])

    sync_one = partial(
        sync_one_municipality,
        conn=conn,
        proposals_store=NeonProposalsStore(conn),
        amnen_store=NeonAmnenStore(conn),
        sync_runs=NeonSyncRunsStore(conn),
        storage=FakeObjectStore(),
        write_target=DIRECT_TO_DATABASE,
        goteborg_api_key=None,
        strict=False,
        fetch=fetch,
    )
    return sync_each_municipality(kommuner, sync_one)


def backend_pid(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT pg_backend_pid() AS pid")
        return cur.fetchone()["pid"]


@needs_database
class OnTheDirectEndpoint(unittest.TestCase):
    """The run loop, with the backend killed during the second Kommun's walk."""

    KOMMUNER = [
        {"safe_name": "falun-2080", "proper_name": "Falun", "code": 2080},
        {"safe_name": "norrkoping-581", "proper_name": "Norrköping", "code": 581},
        {"safe_name": "motala-583", "proper_name": "Motala", "code": 583},
    ]
    DIES_DURING = "norrkoping-581"

    @classmethod
    def setUpClass(cls):
        cls.reader, cls.schema = connect_to_temporary_schema("sync_dropped_connection")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.reader, cls.schema)

    def setUp(self):
        with self.reader.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE proposal_enrichment")
            cur.executemany(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system, voting_threshold) VALUES (%s, %s, %s, true, 50)",
                [(k["code"], k["safe_name"], k["proper_name"]) for k in self.KOMMUNER],
            )

    def session(self):
        """A session of its own on this test's throwaway schema."""
        session = connect(DATABASE_URL)
        with session.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
        self.addCleanup(session.close)
        return session

    def reconnecting_session(self):
        """What `main` holds — with the real default idle check and the real
        bounded ping — pointed at the throwaway schema."""
        conn = ReconnectingConnection(self.session)
        self.addCleanup(conn.close)
        return conn

    def kill(self, conn):
        """Take the backend away, as a suspend does, without telling the client."""
        pid = backend_pid(conn)
        with self.reader.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(%s)", (pid,))

    def walk_that_loses_the_session(self, conn, *, seconds=0.0):
        def walk(safe_name):
            if safe_name == self.DIES_DURING:
                self.kill(conn)
                time.sleep(seconds)

        return walk

    def runs(self):
        with self.reader.cursor() as cur:
            cur.execute(
                "SELECT municipality_safe_name, status, error, finished_at"
                " FROM sync_runs ORDER BY started_at"
            )
            return {row["municipality_safe_name"]: row for row in cur.fetchall()}

    def written(self):
        with self.reader.cursor() as cur:
            cur.execute(
                "SELECT municipality_safe_name, count(*) AS n FROM proposals"
                " GROUP BY municipality_safe_name"
            )
            return {row["municipality_safe_name"]: row["n"] for row in cur.fetchall()}

    def test_before_one_raw_connection_loses_the_kommun_and_every_one_after_it(self):
        """What `main` did until #109, through the same loop. Kept because the
        other two tests only mean something against it."""
        raw = self.session()

        total, failures = run_the_sync(
            raw, self.KOMMUNER, walk=self.walk_that_loses_the_session(raw)
        )

        runs = self.runs()
        self.assertEqual(failures, 2)
        self.assertEqual(runs["falun-2080"]["status"], SUCCEEDED)
        # The Kommun that was walking: its failure could not be written.
        self.assertEqual(runs["norrkoping-581"]["status"], RUNNING)
        # The Kommun after it never even opened a run row.
        self.assertNotIn("motala-583", runs)
        self.assertEqual(self.written(), {"falun-2080": 2})

    def test_a_drop_on_the_write_fails_that_kommun_records_it_and_the_rest_sync(self):
        """The drop lands on the landing itself: no idle gap for the check to
        catch it in. That Kommun fails — per-Kommun isolation working — its
        failure reaches `sync_runs`, and the Kommun after it syncs."""
        conn = self.reconnecting_session()

        total, failures = run_the_sync(
            conn, self.KOMMUNER, walk=self.walk_that_loses_the_session(conn)
        )

        runs = self.runs()
        self.assertEqual(failures, 1)
        self.assertEqual(runs["falun-2080"]["status"], SUCCEEDED)
        self.assertEqual(runs["norrkoping-581"]["status"], FAILED)
        self.assertIn("terminating connection", runs["norrkoping-581"]["error"])
        self.assertIsNotNone(runs["norrkoping-581"]["finished_at"])
        self.assertEqual(runs["motala-583"]["status"], SUCCEEDED)
        # Nothing from the Kommun that failed was transformed or written.
        self.assertEqual(self.written(), {"falun-2080": 2, "motala-583": 2})
        self.assertEqual(total, 4)

    def test_a_walk_longer_than_the_idle_check_loses_nothing(self):
        """The Norrköping case, with the real default `IDLE_CHECK_SECONDS` and
        the real bounded ping: the walk outlasts the check, the landing's
        session is verified first, and the Kommun syncs as if nothing
        happened."""
        conn = self.reconnecting_session()

        total, failures = run_the_sync(
            conn,
            self.KOMMUNER,
            walk=self.walk_that_loses_the_session(conn, seconds=IDLE_CHECK_SECONDS + 1),
        )

        runs = self.runs()
        self.assertEqual(failures, 0)
        self.assertEqual({r["status"] for r in runs.values()}, {SUCCEEDED})
        self.assertEqual(
            self.written(), {"falun-2080": 2, "norrkoping-581": 2, "motala-583": 2}
        )


    def test_a_suspend_during_the_detail_walk_is_repaired_before_the_post_fetch_read(self):
        """ADR 0013's two state reads and this file's proxy, through the real walk.

        The skip decision reads stored state *before* the detail walk; the
        transform reads it again *after*, because it writes ADR 0003 enrichment
        back from it and a pre-walk snapshot would roll back whatever the
        embed/classify job finished meanwhile. The walk is exactly where Neon
        suspends the compute, so everything after it follows a dead session.

        In the order the job runs, the first operation after the walk is the
        landing: that is what finds the session gone and replaces it, and the
        post-fetch read and the transform then run on the new session. This
        drives the real `fetch_municipality_for_sync` over a portal double, so
        the skip decision, the kill mid-walk, the reconnect, the second read and
        the count recorded in `sync_runs` are all the real code.
        """
        base = "https://forslag.example.se/forslag"
        kommun = {
            **self.KOMMUNER[0],
            "base_url": base,
            "active_url": f"{base}/activedata/1",
            "archived_url": f"{base}/archiveddata/1",
        }
        conn = self.reconnecting_session()

        class Response:
            def __init__(self, rows=None, text=""):
                self._rows, self.text = rows, text

            def raise_for_status(self):
                return None

            def json(self):
                return {"rows": self._rows}

        detail_requests: list[str] = []
        suspend_during_walk = {"armed": False}

        def portal(url, timeout=30):
            if "activedata" in url:
                return Response([["aktivt-1", "Ett aktivt förslag", "2026-12-01", 3]])
            if "archiveddata" in url:
                return Response(
                    [["avslutat-1", "Ett avslutat förslag", "Bifallen", "2025-03-01", 214]]
                )
            matter_id = url.rsplit("/", 1)[-1]
            detail_requests.append(matter_id)
            if suspend_during_walk["armed"]:
                suspend_during_walk["armed"] = False
                self.kill(conn)
                # Outlast the real idle check, so the next operation pings first.
                time.sleep(IDLE_CHECK_SECONDS + 1)
            return Response(
                text=f"<html><body><p><strong>Beskrivning</strong> Text för {matter_id}"
                "</p></body></html>"
            )

        def fetch(municipality, *, existing_state, full_refetch, **_kwargs):
            fetched = fetch_municipality_for_sync(
                municipality["safe_name"],
                municipality,
                http_get=portal,
                existing_state=existing_state,
                full_refetch=full_refetch,
            )
            return RawFetch(
                items=list(fetched.proposals),
                active_matter_ids=fetched.active_matter_ids,
                archived_matter_ids=fetched.archived_matter_ids,
                orphan_stamp_allowed=fetched.orphan_stamp_allowed,
            )

        sync_one = partial(
            sync_one_municipality,
            conn=conn,
            proposals_store=NeonProposalsStore(conn),
            amnen_store=NeonAmnenStore(conn),
            sync_runs=NeonSyncRunsStore(conn),
            storage=FakeObjectStore(),
            write_target=DIRECT_TO_DATABASE,
            goteborg_api_key=None,
            strict=False,
            fetch=fetch,
        )

        # First run: nothing stored yet, so both detail pages are read and the
        # Avslutat förslag gets the content_hash that makes it skippable.
        self.assertEqual(sync_one(kommun), 2)
        self.assertEqual(sorted(detail_requests), ["aktivt-1", "avslutat-1"])
        detail_requests.clear()

        # Second run: the compute goes away in the middle of the walk.
        session_before = backend_pid(conn)
        suspend_during_walk["armed"] = True
        written = sync_one(kommun)

        with self.reader.cursor() as cur:
            cur.execute(
                "SELECT status, skipped, error FROM sync_runs"
                " WHERE municipality_safe_name = %s ORDER BY started_at DESC LIMIT 1",
                (kommun["safe_name"],),
            )
            latest = cur.fetchone()
            cur.execute(
                "SELECT description FROM proposals"
                " WHERE municipality_safe_name = %s AND matter_id = %s",
                (kommun["safe_name"], "avslutat-1"),
            )
            kept = cur.fetchone()["description"]

        # The skip applied, and the walk that lost the session was the Aktivt one.
        self.assertEqual(detail_requests, ["aktivt-1"])
        # The Kommun synced in full on a session opened after the drop.
        self.assertEqual(written, 2)
        self.assertEqual(latest["status"], SUCCEEDED, latest["error"])
        self.assertNotEqual(backend_pid(conn), session_before)
        # The count reached sync_runs through the replaced session.
        self.assertEqual(latest["skipped"], 1)
        # And the skipped Förslag kept the details the first run fetched.
        self.assertEqual(kept, "Text för avslutat-1")


@needs_neon(HAS_POOLED, "needs DATABASE_URL (pooled) and DATABASE_URL_UNPOOLED")
class OnThePooledEndpoint(unittest.TestCase):
    """The endpoint the workflow runs on. Nothing here writes a table."""

    def setUp(self):
        require_dev_branch(POOLED_URL, DATABASE_URL)

    def test_the_proxy_and_its_bounded_check_work_through_pgbouncer(self):
        conn = reconnecting(POOLED_URL)
        self.addCleanup(conn.close)

        with conn.transaction(), conn.cursor() as cur:
            cur.execute("SELECT 1 AS one")
            self.assertEqual(cur.fetchone()["one"], 1)
        raw = connect(POOLED_URL)
        self.addCleanup(raw.close)
        self.assertTrue(session_answers(raw, within=5))

    def test_a_killed_server_backend_is_absorbed_by_pgbouncer(self):
        """Why the pooled drop needs a real suspend to test. PgBouncer holds the
        client's connection and hands the next transaction a new server
        backend, so the client never sees `pg_terminate_backend` at all. What
        it does see is the pooler itself going away, which is what a suspend
        does — see `ThroughARealSuspend`."""
        client = connect(POOLED_URL)
        killer = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
        self.addCleanup(client.close)
        self.addCleanup(killer.close)

        pid = backend_pid(client)
        with killer.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(%s)", (pid,))

        self.assertNotEqual(backend_pid(client), pid)
        self.assertFalse(client.closed)


@needs_neon(
    HAS_POOLED and SUSPEND_PROOF,
    "opt-in (about six minutes): set SYNC_SUSPEND_PROOF=1 as well as RUN_NEON_TESTS=1",
)
class ThroughARealSuspend(unittest.TestCase):
    """The pooled endpoint, the real run loop, and a real scale-to-zero.

    Nothing else may touch the branch while this runs, or the compute will not
    suspend. The control connection is what says whether it did: it is used
    once, left idle through the walk, and must come back dead. If it comes back
    alive the test fails, because then nothing here was proved.
    """

    KOMMUNER = [
        {"safe_name": f"sync-drop-proof-{n}", "proper_name": f"Drop proof {n}", "code": 990000 + n}
        for n in (1, 2, 3)
    ]
    DIES_DURING = "sync-drop-proof-2"

    def setUp(self):
        require_dev_branch(POOLED_URL, DATABASE_URL)
        self.admin = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
        self.addCleanup(self.admin.close)
        self.addCleanup(self.remove_synthetic_kommuner)
        self.remove_synthetic_kommuner()
        with self.admin.cursor() as cur:
            cur.executemany(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system, voting_threshold) VALUES (%s, %s, %s, false, 50)",
                [(k["code"], k["safe_name"], k["proper_name"]) for k in self.KOMMUNER],
            )

    def remove_synthetic_kommuner(self):
        names = [k["safe_name"] for k in self.KOMMUNER]
        admin = psycopg.connect(DATABASE_URL, autocommit=True)
        try:
            with admin.cursor() as cur:
                for table in (
                    "proposal_enrichment",
                    "proposals",
                    "sync_raw_payloads",
                    "sync_runs",
                    "decision_mappings",
                    "municipalities",
                ):
                    column = "safe_name" if table == "municipalities" else "municipality_safe_name"
                    cur.execute(f"DELETE FROM {table} WHERE {column} = ANY(%s)", (names,))
        finally:
            admin.close()

    def test_a_walk_that_outlasts_scale_to_zero_loses_nothing(self):
        conn = reconnecting(POOLED_URL)
        self.addCleanup(conn.close)
        control = connect(POOLED_URL)
        self.addCleanup(control.close)
        backend_pid(control)
        self.admin.close()  # nothing may keep the compute awake during the walk

        def walk(safe_name):
            if safe_name == self.DIES_DURING:
                time.sleep(SUSPEND_WALK_SECONDS)

        total, failures = run_the_sync(conn, self.KOMMUNER, walk=walk)

        with self.assertRaises(psycopg.OperationalError, msg="the compute never suspended"):
            backend_pid(control)
        self.assertTrue(control.closed)

        check = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
        self.addCleanup(check.close)
        with check.cursor() as cur:
            cur.execute(
                "SELECT municipality_safe_name, status FROM sync_runs"
                " WHERE municipality_safe_name = ANY(%s)",
                ([k["safe_name"] for k in self.KOMMUNER],),
            )
            statuses = {row["municipality_safe_name"]: row["status"] for row in cur.fetchall()}
        self.assertEqual(failures, 0)
        self.assertEqual(total, 6)
        self.assertEqual(set(statuses.values()), {SUCCEEDED}, statuses)
        self.assertEqual(len(statuses), 3)


if __name__ == "__main__":
    unittest.main()
