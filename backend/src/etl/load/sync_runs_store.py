"""The sync's bookkeeping: one run row per Kommun, and the raw feed it saw.

Two tables, one adapter, because the two writes are one story — a run row is
opened, the payload it fetched is landed against it, and the row is then closed
as succeeded or failed. Splitting them would put the run id in the job's hands
for no benefit.

**Per-Kommun isolation is the whole point of the run row.** The daily job walks
53 Kommuner; one broken feed must not fail the other 52. So the *counter*
writes here are deliberately *survivable*: a bookkeeping failure is logged and
swallowed rather than raised, because the alternative is that failing to record
a Kommun's failure also stops the next Kommun from syncing.

`skipped` joins `rows_seen` and `rows_upserted` as the third counter, and it
carries weight the other two do not: it is the only evidence that ADR 0013's
detail skip did anything. A run that skipped 200 detail pages and one that
fetched all 200 write identical rows and differ only in how long they took, so
without a recorded count the saving can be timed but never audited — and nor
can the day the skip quietly stops applying.

Two methods are not bookkeeping and do not get that treatment:

* `start` runs before any work, and its failure means the database is
  unreachable — there is nothing left to isolate at that point.
* `land_raw_payload` **raises**, because what it writes is not a counter. Raw
  first, transform second (Phase 2): the payload is landed with the extractor's
  output *before* anything normalizes it, so a transform bug can be re-run over
  exactly what the fetch saw. Re-fetching instead would mean walking a Kommun's
  whole archive one rate-limited detail page at a time, and ADR 0007 records
  that we do not know whether an archived feed still serves what it served
  yesterday. The landed payload is also the substrate for the ADR 0007
  verification. Swallowing a failed landing would leave the transform running
  and `proposals` written from a payload nothing stored — a silent loss of the
  evidence, which is worse than the Kommun failing. So a landing failure fails
  that Kommun's run (recorded, with its error, by `fail`) and the job moves to
  the next one. That is still per-Kommun isolation; it is just isolation at the
  Kommun boundary rather than at the statement.

**Survivable was never meant to mean "give up quietly".** The first unattended
national sync (#109) proved the difference: Neon suspended the compute during a
Kommun's walk, `fail` was called on a dead session, `_survivable` logged
*"Could not record a failed run … the connection is closed"* and swallowed it,
and the only trace left of that Kommun was a `running` row that stayed
`running`. So the counter writes now reach for a live session before they
settle for a log line — see `_survivable` for exactly how far that goes and why
it is the one write in the codebase allowed to be re-issued. `land_raw_payload`
still raises and is still never re-issued: the distinction that matters is
between a counter and the fetch itself, and nothing here flattens it.
"""

from __future__ import annotations

import logging
from typing import Mapping, Optional, Protocol

from etl.infra.db import fetch

logger = logging.getLogger(__name__)

RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"

# The `error` text — not a status — of a run row whose job never came back.
# `sync_runs.status` is CHECK-constrained to the three values above, so such a
# run is a `failed` one, and this text is how it says it was worked out rather
# than reported: nobody recorded a result for it. Reusing `failed` keeps every
# "how did this Kommun's last few runs go?" query reading the same three states.
NEVER_FINISHED_ERROR = (
    "never finished: no result was ever recorded for this run, and a later run "
    "for the same Kommun has started. The job died before it could close the "
    "row; finished_at is left empty because nobody knows when — see issue #109."
)


class SyncRunsStore(Protocol):
    """Structural type for the bookkeeping adapter `jobs.sync_proposals` needs."""

    def start(self, municipality_safe_name: str) -> Optional[str]: ...

    def land_raw_payload(
        self, run_id: Optional[str], municipality_safe_name: str, payload: Mapping
    ) -> None:
        """Store the fetch verbatim. **Raises if it cannot** — see the module
        docstring: a payload that was not landed must not be transformed."""
        ...

    def succeed(
        self,
        run_id: Optional[str],
        *,
        rows_seen: int,
        rows_upserted: int,
        skipped: int = 0,
    ) -> None: ...

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
        skipped: int = 0,
    ) -> None:
        """Close a run as failed. `error` is whatever the caller caught — an
        exception, a string, anything — and the store renders it into the
        non-empty bounded text the `sync_runs` CHECK constraint demands, so no
        caller has to remember to stringify first."""
        ...


def truncate_error(error: object, *, limit: int = 4000) -> str:
    """A non-empty, bounded error string.

    `sync_runs.error` is NOT NULL for a failed row — a failure that cannot say
    why is indistinguishable from a Kommun with no Förslag — so an exception
    whose `str()` is empty (a bare `KeyError`, say) still has to yield text.
    Feed parsers can raise with a whole response body attached, hence the cap.
    """
    text = str(error).strip() or repr(error)
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text


class NeonSyncRunsStore:
    """Bookkeeping adapter backed by a psycopg connection to Neon."""

    def __init__(self, conn):
        self._conn = conn

    def start(self, municipality_safe_name: str) -> Optional[str]:
        """Open this Kommun's run row, after settling any that never closed.

        A run that dies mid-Kommun leaves `running` behind, and nothing about
        that row distinguishes "in progress" from "died three hours ago" — the
        national sync of #109 left `norrkoping-581` running for good. The next
        run for the same Kommun is the thing that can tell: it is here, so the
        previous one is not in progress. It records that rather than leaving the
        row to be read as a live one.

        **The limit of this, recorded rather than fixed here.** A stale row is
        settled only when *its own* Kommun runs again. Between runs, a reader of
        `sync_runs` still cannot tell a live `running` row from a dead one, and a
        Kommun that drops out of `municipalities_for_sync` (no longer Ansluten,
        or the run was limited to one Kommun) keeps its dead row until it comes
        back. Closing that gap means settling stale rows across all Kommuner at
        the start of `main`, which is a decision about concurrent runs this
        change does not make — see PR #110.
        """
        self._settle_unfinished_runs(municipality_safe_name)
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sync_runs (municipality_safe_name, status)"
                " VALUES (%s, %s) RETURNING id",
                (municipality_safe_name, RUNNING),
            )
            return str(cur.fetchone()["id"])

    def unfinished_runs(self, municipality_safe_name: str) -> list[dict]:
        """This Kommun's run rows still marked `running`, oldest first.

        Empty during a healthy sync of any other Kommun, and empty between
        runs. A row in here outside the Kommun's own sync window is a run that
        died — which is the question `sync_runs` could not answer before.
        """
        return fetch(
            self._conn,
            "SELECT id, started_at FROM sync_runs"
            " WHERE municipality_safe_name = %s AND status = %s"
            " ORDER BY started_at",
            (municipality_safe_name, RUNNING),
        )

    def _settle_unfinished_runs(self, municipality_safe_name: str) -> None:
        """Close every still-`running` row for this Kommun as never finished.

        Bookkeeping about a *previous* run, so it is survivable twice over: a
        read that fails is logged and today's sync proceeds, and each UPDATE
        goes through `_survivable`. Failing to tidy yesterday's row must not be
        the reason this Kommun does not sync today.

        `AND status = 'running'` on the UPDATE means the one case this could get
        wrong — a second sync of the *same* Kommun genuinely running at the same
        time, which `sync_raw_payloads` already cannot represent, since it holds
        one row per Kommun — settles to the real run's own `succeeded` or
        `failed` whenever that run closes.

        `finished_at` is left NULL. Nobody knows when the run died, and stamping
        `now()` would record when it was *noticed*, making the row's duration
        read as a run that went on for a day. The moment it was settled is not
        lost: it is the `started_at` of the next row for the same Kommun.
        """
        try:
            unfinished = self.unfinished_runs(municipality_safe_name)
        except Exception as error:
            logger.warning(
                "Could not check %s for runs that never finished: %s",
                municipality_safe_name,
                error,
            )
            return
        for run in unfinished:
            run_id = str(run["id"])
            logger.warning(
                "Run %s for %s never finished (started %s); recording it as failed",
                run_id,
                municipality_safe_name,
                run.get("started_at"),
            )
            self._survivable(
                "record a never-finished run for",
                run_id,
                "UPDATE sync_runs SET status = %s, error = %s"
                " WHERE id = %s AND status = %s",
                (FAILED, NEVER_FINISHED_ERROR, run_id, RUNNING),
            )

    def land_raw_payload(
        self, run_id: Optional[str], municipality_safe_name: str, payload: Mapping
    ) -> None:
        """Land one Kommun's fetch as JSONB. **Not survivable — this raises.**

        Every other write here is a counter, and losing a counter costs a line
        in a report. Losing this costs the fetch itself: the transform would
        run on, `proposals` would be written from a payload nothing stored, and
        the row the ADR 0007 verification reads back would be yesterday's or
        absent. An item psycopg cannot serialise and a failed INSERT both land
        here, and both mean the same thing — raw first did not happen, so
        transform second must not.
        """
        from psycopg.types.json import Json

        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sync_raw_payloads"
                " (municipality_safe_name, sync_run_id, fetched_at, payload)"
                " VALUES (%s, %s, now(), %s)"
                " ON CONFLICT (municipality_safe_name) DO UPDATE SET"
                " sync_run_id = EXCLUDED.sync_run_id,"
                " fetched_at = EXCLUDED.fetched_at,"
                " payload = EXCLUDED.payload",
                (municipality_safe_name, run_id, Json(dict(payload))),
            )

    def succeed(
        self,
        run_id: Optional[str],
        *,
        rows_seen: int,
        rows_upserted: int,
        skipped: int = 0,
    ) -> None:
        self._close(run_id, SUCCEEDED, None, rows_seen, rows_upserted, skipped)

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
        skipped: int = 0,
    ) -> None:
        self._close(
            run_id, FAILED, truncate_error(error), rows_seen, rows_upserted, skipped
        )

    def _close(self, run_id, status, error, rows_seen, rows_upserted, skipped=0) -> None:
        if run_id is None:
            return
        self._survivable(
            f"record a {status} run for",
            run_id,
            "UPDATE sync_runs SET status = %s, error = %s, finished_at = now(),"
            " rows_seen = %s, rows_upserted = %s, skipped = %s WHERE id = %s",
            (status, error, rows_seen, rows_upserted, skipped, run_id),
        )

    def _survivable(self, what: str, subject: object, sql: str, params) -> None:
        """Run one counter write; reach for a live session if the session died;
        log and continue if it still fails.

        Bookkeeping must never be the reason a Kommun takes the run down with
        it. The connection is autocommit, so a failed statement here leaves the
        next Kommun's statements unaffected. Only the run-row writes come
        through here — `land_raw_payload` deliberately does not, because what
        it stores is the fetch rather than a count of it.

        **Why this one write may be re-issued when nothing else may.** #109's
        worst case is precisely a `fail` whose connection is what failed: the
        Kommun died *because* the session died, so the write that would record
        the death is issued on a corpse and the failure leaves no trace at all.
        `ReconnectingConnection` covers most of that by reconnecting before this
        statement; what is left is the drop that lands on the statement itself,
        and for that the write has to be issued again on a new session.

        Three things make re-issuing this specific statement safe, and all three
        have to hold:

        * it is **outside a transaction** — `reconnect` refuses inside one, so a
          half-written Kommun can never be resumed on a fresh session;
        * it is **idempotent**: an UPDATE of one row by primary key to constants
          the caller already has. Running it twice leaves exactly what running
          it once leaves, so it does not matter whether the lost session
          committed the first one;
        * it is re-issued **only when the session is what failed**, as psycopg
          records it — see `_replace_a_dead_session`. A CHECK violation, a
          malformed id, a lock or statement timeout is the statement failing on
          a healthy session, and none of them is re-issued.

        None of that is true of `land_raw_payload` (not a counter, and its
        failure must stop the Kommun) or of the two-table Förslag write (one
        transaction, ADR 0008), and neither is re-issued anywhere.
        """
        try:
            self._execute(sql, params)
            return
        except Exception as error:
            first = error

        if not self._replace_a_dead_session():
            logger.warning("Could not %s %s: %s", what, subject, first)
            return

        logger.info(
            "The session died trying to %s %s (%s); re-issuing on a new session",
            what,
            subject,
            first,
        )
        try:
            self._execute(sql, params)
        except Exception as error:
            logger.warning(
                "Could not %s %s on a new session either: %s (first: %s)",
                what,
                subject,
                error,
                first,
            )

    def _replace_a_dead_session(self) -> bool:
        """A new session if, and only if, the old one died. **Never raises.**

        *Whether it died* is psycopg's verdict — the connection's `closed` —
        and not the exception's class, because the class cannot tell. In
        psycopg 3.3.5 `AdminShutdown` (57P01), which is what a Neon suspend and
        `pg_terminate_backend` produce, is an `OperationalError`; so are
        `QueryCanceled` (57014), `DeadlockDetected` (40P01), `LockNotAvailable`
        (55P03) and `SerializationFailure` (40001), each of them a statement
        failing on a perfectly healthy session. The right case and the wrong
        ones share a class, and `AdminShutdown` carries a sqlstate like the
        rest, so neither the class nor the sqlstate separates them. psycopg
        does: it marks the connection closed after the first and leaves it open
        after the others. Throwing away a healthy session to re-issue a write
        the database refused on its merits is exactly what must not happen.

        Opening the new session can fail as well — a compute Neon has just
        suspended is often still cold-starting when the reconnect arrives — and
        that is still bookkeeping failing, so it is logged and answered with
        False rather than raised. Raising here would turn `succeed` into a
        failed Kommun, stop `start` from opening today's run over yesterday's
        row, and replace a Kommun's real error with a connect error in `fail`.

        A raw connection has no way to open a new session, so a store handed
        one keeps the old behaviour: the write is logged and dropped.
        """
        if not self._conn.closed:
            return False
        reconnect = getattr(self._conn, "reconnect", None)
        if reconnect is None:
            return False
        try:
            return bool(reconnect())
        except Exception as error:
            logger.warning("Could not open a new session for the bookkeeping: %s", error)
            return False

    def _execute(self, sql: str, params) -> None:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)


class MemorySyncRunsStore:
    """In-memory bookkeeping adapter for tests.

    Holds the run rows as dicts in the order they were opened, which is what
    the job's tests assert on: that every Kommun got a row, and that a Kommun
    that threw got a `failed` row rather than none. `start` settles a Kommun's
    unfinished rows the way the Neon store does, so a test can say what a
    second run finds after a first one died.

    Nothing here can fail, so it says nothing about what the job does when a
    bookkeeping write *does* fail. Tests that want that override a method to
    raise (see `tests/jobs/test_sync_runs.py`), or drive `NeonSyncRunsStore`
    against a connection whose `execute` raises
    (`tests/etl/load/test_sync_runs_survivability.py`).
    """

    def __init__(self):
        self.runs: list[dict] = []
        self.raw_payloads: dict[str, dict] = {}

    def start(self, municipality_safe_name: str) -> str:
        for run in self.unfinished_runs(municipality_safe_name):
            run.update(status=FAILED, error=NEVER_FINISHED_ERROR)
        run_id = str(len(self.runs))
        self.runs.append(
            {
                "id": run_id,
                "municipality_safe_name": municipality_safe_name,
                "status": RUNNING,
                "error": None,
                "rows_seen": 0,
                "rows_upserted": 0,
                "skipped": 0,
                "finished": False,
            }
        )
        return run_id

    def land_raw_payload(
        self, run_id: Optional[str], municipality_safe_name: str, payload: Mapping
    ) -> None:
        self.raw_payloads[municipality_safe_name] = {
            "sync_run_id": run_id,
            "payload": dict(payload),
        }

    def succeed(
        self,
        run_id: Optional[str],
        *,
        rows_seen: int,
        rows_upserted: int,
        skipped: int = 0,
    ) -> None:
        self._close(run_id, SUCCEEDED, None, rows_seen, rows_upserted, skipped)

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
        skipped: int = 0,
    ) -> None:
        self._close(
            run_id, FAILED, truncate_error(error), rows_seen, rows_upserted, skipped
        )

    def _close(self, run_id, status, error, rows_seen, rows_upserted, skipped=0) -> None:
        if run_id is None:
            return
        run = self.runs[int(run_id)]
        run.update(
            status=status,
            error=error,
            rows_seen=rows_seen,
            rows_upserted=rows_upserted,
            skipped=skipped,
            finished=True,
        )

    def unfinished_runs(self, municipality_safe_name: str) -> list[dict]:
        return [
            run
            for run in self.by_municipality(municipality_safe_name)
            if run["status"] == RUNNING
        ]

    def by_municipality(self, municipality_safe_name: str) -> list[dict]:
        return [
            run
            for run in self.runs
            if run["municipality_safe_name"] == municipality_safe_name
        ]
