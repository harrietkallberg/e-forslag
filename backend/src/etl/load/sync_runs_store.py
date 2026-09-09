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
"""

from __future__ import annotations

import logging
from typing import Mapping, Optional, Protocol

logger = logging.getLogger(__name__)

RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"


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
        self, run_id: Optional[str], *, rows_seen: int, rows_upserted: int
    ) -> None: ...

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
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
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sync_runs (municipality_safe_name, status)"
                " VALUES (%s, %s) RETURNING id",
                (municipality_safe_name, RUNNING),
            )
            return str(cur.fetchone()["id"])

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
        self, run_id: Optional[str], *, rows_seen: int, rows_upserted: int
    ) -> None:
        self._close(run_id, SUCCEEDED, None, rows_seen, rows_upserted)

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
    ) -> None:
        self._close(run_id, FAILED, truncate_error(error), rows_seen, rows_upserted)

    def _close(self, run_id, status, error, rows_seen, rows_upserted) -> None:
        if run_id is None:
            return
        self._survivable(
            f"record a {status} run for",
            run_id,
            "UPDATE sync_runs SET status = %s, error = %s, finished_at = now(),"
            " rows_seen = %s, rows_upserted = %s WHERE id = %s",
            (status, error, rows_seen, rows_upserted, run_id),
        )

    def _survivable(self, what: str, subject: object, sql: str, params) -> None:
        """Run one counter write; log and continue if it fails.

        Bookkeeping must never be the reason a Kommun takes the run down with
        it. The connection is autocommit, so a failed statement here leaves the
        next Kommun's statements unaffected. Only the run-row writes come
        through here — `land_raw_payload` deliberately does not, because what
        it stores is the fetch rather than a count of it.
        """
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, params)
        except Exception as exc:
            logger.warning("Could not %s %s: %s", what, subject, exc)


class MemorySyncRunsStore:
    """In-memory bookkeeping adapter for tests.

    Holds the run rows as dicts in the order they were opened, which is what
    the job's tests assert on: that every Kommun got a row, and that a Kommun
    that threw got a `failed` row rather than none.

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
        run_id = str(len(self.runs))
        self.runs.append(
            {
                "id": run_id,
                "municipality_safe_name": municipality_safe_name,
                "status": RUNNING,
                "error": None,
                "rows_seen": 0,
                "rows_upserted": 0,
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
        self, run_id: Optional[str], *, rows_seen: int, rows_upserted: int
    ) -> None:
        self._close(run_id, SUCCEEDED, None, rows_seen, rows_upserted)

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: object,
        rows_seen: int = 0,
        rows_upserted: int = 0,
    ) -> None:
        self._close(run_id, FAILED, truncate_error(error), rows_seen, rows_upserted)

    def _close(self, run_id, status, error, rows_seen, rows_upserted) -> None:
        if run_id is None:
            return
        run = self.runs[int(run_id)]
        run.update(
            status=status,
            error=error,
            rows_seen=rows_seen,
            rows_upserted=rows_upserted,
            finished=True,
        )

    def by_municipality(self, municipality_safe_name: str) -> list[dict]:
        return [
            run
            for run in self.runs
            if run["municipality_safe_name"] == municipality_safe_name
        ]
