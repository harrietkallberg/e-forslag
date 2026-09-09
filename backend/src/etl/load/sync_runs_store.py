"""The sync's bookkeeping: one run row per Kommun, and the raw feed it saw.

Two tables, one adapter, because the two writes are one story — a run row is
opened, the payload it fetched is landed against it, and the row is then closed
as succeeded or failed. Splitting them would put the run id in the job's hands
for no benefit.

**Per-Kommun isolation is the whole point of the run row.** The daily job walks
53 Kommuner; one broken feed must not fail the other 52. So every method here
is deliberately *survivable*: a bookkeeping failure is logged and swallowed
rather than raised, because the alternative is that failing to record a
Kommun's failure also stops the next Kommun from syncing. The one exception is
`start`, which runs before any work and whose failure means the database is
unreachable — there is nothing to isolate at that point.

Raw first, transform second (Phase 2). `land_raw_payload` is called with the
extractor's output *before* anything normalizes it, so a transform bug can be
re-run over exactly what the fetch saw. Re-fetching instead would mean walking
a Kommun's whole archive one rate-limited detail page at a time, and ADR 0007
records that we do not know whether an archived feed still serves what it
served yesterday.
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
    ) -> None: ...

    def succeed(
        self, run_id: Optional[str], *, rows_seen: int, rows_upserted: int
    ) -> None: ...

    def fail(
        self,
        run_id: Optional[str],
        *,
        error: str,
        rows_seen: int = 0,
        rows_upserted: int = 0,
    ) -> None: ...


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
        from psycopg.types.json import Json

        self._survivable(
            "land raw payload for",
            municipality_safe_name,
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
        error: str,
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
        """Run one bookkeeping write; log and continue if it fails.

        Bookkeeping must never be the reason a Kommun takes the run down with
        it. The connection is autocommit, so a failed statement here leaves the
        next Kommun's statements unaffected.
        """
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, params)
        except Exception as exc:  # pragma: no cover - exercised by the memory double
            logger.warning("Could not %s %s: %s", what, subject, exc)


class MemorySyncRunsStore:
    """In-memory bookkeeping adapter for tests.

    Holds the run rows as dicts in the order they were opened, which is what
    the job's tests assert on: that every Kommun got a row, and that a Kommun
    that threw got a `failed` row rather than none.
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
        error: str,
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
