"""The ETL's Postgres connection, read from the environment — never inlined.

ADR 0007 replaces Supabase with Neon, and losing PostgREST turns every
`.table(...)` call in this package into SQL. This module is the single place
that turns an environment variable into a psycopg connection, so no store has
to know where the credentials live.

`DATABASE_URL` is the pooled string: its hostname carries a `-pooler` suffix
and it routes through PgBouncer in transaction mode. That is what the ETL
wants — many short statements, no session state. DDL and bulk loads live in
`migration/` and take `DATABASE_URL_UNPOOLED` instead.

Connections are opened with **autocommit on**, which is what the Supabase
client effectively gave us: every statement stood alone. `sync_proposals`
catches per-Kommun failures and carries on to the next Kommun, and inside an
open transaction the first failed statement would poison the connection for
all of them.

`connect` returns a session, and on Neon a session is not something a batch
job can assume it still has. The compute scales to zero after a few minutes
idle, and `jobs.sync_proposals` goes idle *inside* every Kommun — it reads the
existing state, then walks a rate-limited archive for minutes with no database
traffic, then writes. `ReconnectingConnection` below is what the job holds
instead of a raw connection, so a compute that went away during the walk costs
a reconnect rather than the rest of the run. `api/lib/db.js` guards the same
hazard on the Node side by letting the pool discard a dropped idle client.

The production tripwire below is deliberately duplicated from
`migration.neon_connection` rather than imported. That package exists to move
the corpus off Supabase and is meant to be deleted with it (see the docstring
on `migration.supabase_to_neon.fetch_all`); the pipeline must not be holding
its hand when it goes.
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Collection, Iterable, Mapping, Optional, Sequence

logger = logging.getLogger(__name__)

POOLED_ENV = "DATABASE_URL"
DIRECT_ENV = "DATABASE_URL_UNPOOLED"

PRODUCTION_BRANCH_ID = "br-muddy-band-b1apd9ov"


def repo_root() -> Path:
    # src/etl/infra/db.py -> infra -> etl -> src -> backend -> repo
    return Path(__file__).resolve().parents[4]


def load_env() -> None:
    """Load `.env.local` from the repo root and from `backend/`, if present.

    Both files are gitignored. `.env.local` at the root holds the Neon
    connection strings and the branch's S3 credentials; `backend/.env.local`
    holds the API secrets. A no-op in CI, where there are no files and the
    runner injects secrets straight into `os.environ`.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is a hard dependency
        return
    root = repo_root()
    load_dotenv(root / ".env.local")
    load_dotenv(root / "backend" / ".env.local")


def guard_not_production(url: str) -> None:
    """Refuse the production branch.

    Writing to production is gated to a human
    (`docs/specs/neon-migration/README.md`). A Neon endpoint host does not name
    its branch, so this catches only the explicit form; it is a tripwire, not a
    security boundary.
    """
    if PRODUCTION_BRANCH_ID in url:
        raise RuntimeError(
            "Refusing to connect: this connection string names the production "
            "branch. Writing to production is gated to a human."
        )


def database_url() -> str:
    """The pooled connection string the ETL runs on."""
    url = os.environ.get(POOLED_ENV) or os.environ.get(DIRECT_ENV)
    if not url:
        raise RuntimeError(
            f"{POOLED_ENV} is not set. It lives in the gitignored .env.local; "
            "never hardcode a connection string."
        )
    guard_not_production(url)
    return url


# Every wait on the network is bounded. Without these, a socket left half-open by
# a network blip or a pooler that reclaimed without a reset blocks the job until
# the OS gives up on TCP — minutes to hours — and a hang is worse than a failure:
# a failure is caught and written to `sync_runs`, a hang writes nothing until the
# workflow's 360-minute limit kills it.
#
# * `connect_timeout` bounds opening a session, including one to a compute that
#   is still cold-starting after a suspend.
# * TCP keepalives notice a peer that disappeared while the session sat idle.
# * `tcp_user_timeout` bounds how long sent data may go unacknowledged, which is
#   what a statement sent into a dead connection waits on. Linux honours it —
#   the sync runs on `ubuntu-latest` — and libpq ignores it elsewhere.
#
# These are libpq client settings, so they behave the same on the pooled and the
# direct endpoint; none of them is sent to the server as session state.
CONNECT_OPTIONS = {
    "connect_timeout": 10,
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 3,
    "tcp_user_timeout": 60_000,
}


def _checked(url: str | None) -> str:
    """The URL to use, having passed the production tripwire exactly once."""
    if url is None:
        return database_url()
    guard_not_production(url)
    return url


def _open(url: str):
    import psycopg
    from psycopg.rows import dict_row

    return psycopg.connect(url, autocommit=True, row_factory=dict_row, **CONNECT_OPTIONS)


def connect(url: str | None = None):
    """Open an autocommit psycopg connection with dict rows.

    `dict_row` keeps every store returning the same `list[dict]` PostgREST did,
    so nothing downstream of the stores had to change shape.
    """
    return _open(_checked(url))


# How long a session may sit unused before the next operation checks it is still
# there. Neon's scale-to-zero default is five minutes and is not configurable on
# this plan, so the check has to be on our side. The cost is one `SELECT 1` per
# operation that follows a genuinely idle gap — never per statement, and never
# during the walk itself.
IDLE_CHECK_SECONDS = 30.0

# How long that check waits for its answer. The check exists to find out whether
# a session is still there, so it must not be the thing that hangs on one that
# is not: past this, the session is treated as gone and replaced.
PING_TIMEOUT_SECONDS = 5.0


def session_answers(conn, *, within: float) -> bool:
    """Whether `conn` answers `SELECT 1` within `within` seconds.

    Driven through libpq's asynchronous calls with a deadline on every wait,
    rather than `cursor().execute()`, which has no client-side timeout and would
    block for as long as the OS keeps a half-open socket. Any failure — a socket
    libpq reports as gone, a result that is not rows, a deadline that passes —
    is the same answer: this session is not one to write through.
    """
    import select

    from psycopg import pq

    pgconn = conn.pgconn
    deadline = time.monotonic() + within

    def wait(*, writing: bool) -> bool:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        sock = [pgconn.socket]
        ready = select.select([] if writing else sock, sock if writing else [], [], remaining)
        return bool(ready[0] or ready[1])

    try:
        pgconn.send_query(b"SELECT 1")
        while pgconn.flush():
            if not wait(writing=True):
                return False
        while True:
            pgconn.consume_input()
            if not pgconn.is_busy():
                break
            if not wait(writing=False):
                return False
        answered = True
        while (result := pgconn.get_result()) is not None:
            answered = answered and result.status == pq.ExecStatus.TUPLES_OK
        return answered
    except Exception:
        return False


class ReconnectingConnection:
    """A psycopg connection the stores can keep holding across an idle window.

    Neon suspends an idle compute and the session goes with it. The sync holds
    one connection for all 53 Kommuner and goes idle *inside* each of them, so
    without this a single suspension ends the run: the Kommun that noticed dies
    on a broken session, and every Kommun after it dies on a closed one.

    The whole of the fix happens **before a new operation**, never during one:

    * outside a transaction, an operation on a connection that is closed, or
      that has been idle longer than `idle_check_seconds` and does not answer
      `SELECT 1` within `PING_TIMEOUT_SECONDS`, gets a new session first;
    * **inside a transaction, nothing reconnects.** The session *is* the unit of
      work there, so a new one would resume a half-written Kommun on a
      connection that never saw its `BEGIN`. `proposals_store` writes one
      Förslag across two tables in one transaction on purpose (ADR 0008), and a
      silent retry of a partial write is worse than the drop it papers over. A
      drop mid-write fails that Kommun, and `sync_each_municipality` moves to
      the next one — which is what per-Kommun isolation is for.

    Nothing here retries a statement. A statement that failed stays failed; the
    reconnect only ever happens *ahead* of one. The single exception in this
    codebase is `NeonSyncRunsStore._survivable`, which asks for a fresh session
    after the session died to re-issue one idempotent bookkeeping UPDATE, and
    says at length why it is allowed to.

    `closed` is how anything outside reads whether the session died, and it is
    psycopg's own verdict rather than a guess from an exception's class — see
    `NeonSyncRunsStore._replace_a_dead_session` for why the class cannot tell.

    A new session is a new session: nothing session-scoped survives it. The ETL
    sets none — it runs on the pooled endpoint, where PgBouncer's transaction
    mode forbids session state anyway (see the header of `api/lib/db.js`). A
    caller that needs some, such as a test pinned to a throwaway schema, puts it
    in the factory it passes in.

    `ping` and `clock` are there for tests, which drive this with doubles that
    have no libpq connection underneath and no reason to wait in real time.
    """

    def __init__(
        self,
        open_connection: Callable[[], object],
        *,
        idle_check_seconds: float = IDLE_CHECK_SECONDS,
        ping: Callable[[object], bool] = lambda conn: session_answers(
            conn, within=PING_TIMEOUT_SECONDS
        ),
        clock: Callable[[], float] = time.monotonic,
    ):
        self._open_connection = open_connection
        self._idle_check_seconds = idle_check_seconds
        self._ping = ping
        self._clock = clock
        self._conn = None
        self._last_used: Optional[float] = None
        self._depth = 0

    @property
    def closed(self) -> bool:
        """Whether the session in hand is unusable, by psycopg's own account."""
        return self._conn is None or bool(self._conn.closed)

    def cursor(self, *args, **kwargs):
        return self._live().cursor(*args, **kwargs)

    @contextmanager
    def transaction(self, *args, **kwargs):
        """Delegate to psycopg's transaction, with reconnecting suspended inside it."""
        conn = self._live()
        self._depth += 1
        try:
            with conn.transaction(*args, **kwargs) as tx:
                yield tx
        finally:
            self._depth -= 1

    def reconnect(self) -> bool:
        """Replace the session with a new one. False while a transaction is open.

        Raises whatever opening the new session raises: a compute still
        cold-starting after a suspend can refuse, and only the caller knows
        whether that is survivable.
        """
        if self._depth:
            return False
        self._replace()
        return True

    def close(self) -> None:
        self._discard()

    def __enter__(self) -> "ReconnectingConnection":
        return self

    def __exit__(self, *_exc) -> bool:
        self.close()
        return False

    def _live(self):
        if self._depth:
            # See the class docstring: mid-transaction a drop is this Kommun's
            # failure, not something to paper over.
            return self._conn
        if self.closed:
            self._replace()
        elif self._idle_long_enough_to_check() and not self._ping(self._conn):
            logger.info("The database session did not survive an idle window; reconnecting")
            self._replace()
        self._last_used = self._clock()
        return self._conn

    def _idle_long_enough_to_check(self) -> bool:
        if self._last_used is None:
            return False
        return (self._clock() - self._last_used) >= self._idle_check_seconds

    def _replace(self) -> None:
        self._discard()
        self._conn = self._open_connection()
        self._last_used = self._clock()

    def _discard(self) -> None:
        conn, self._conn = self._conn, None
        if conn is None:
            return
        try:
            conn.close()
        except Exception:  # pragma: no cover - closing a session that is already gone
            pass


def reconnecting(url: str | None = None) -> ReconnectingConnection:
    """A `ReconnectingConnection` over `connect`, for jobs that outlive a session.

    The production tripwire runs once, here: every session it opens afterwards
    is to the same URL.
    """
    url = _checked(url)
    return ReconnectingConnection(lambda: _open(url))


# ADR 0008 keys every table that describes a Förslag on this pair.
NATURAL_KEY = ("municipality_safe_name", "matter_id")


def fetch(conn, sql: str, params: Sequence = ()) -> list[dict]:
    """Run one read and return its rows as plain dicts."""
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def check_columns(fields: Iterable[str], owned: Collection[str], *, table: str) -> None:
    """Raise unless every field names a column `table` actually has.

    PostgREST answered an unknown column with a 400; silently dropping one here
    would turn a typo into data that quietly never gets written.
    """
    unknown = sorted(set(fields) - set(owned))
    if unknown:
        raise ValueError(f"{table} has no column " + ", ".join(unknown))


def jsonb(row: Mapping, *columns: str) -> dict:
    """Wrap the named columns for a jsonb parameter.

    psycopg will not adapt a bare list or dict to jsonb; it needs `Json`.
    """
    from psycopg.types.json import Json

    out = dict(row)
    for column in columns:
        if out.get(column) is not None:
            out[column] = Json(out[column])
    return out


def upsert_sql(
    table: str,
    columns: Sequence[str],
    *,
    conflict: Sequence[str],
    keep_existing: Collection[str] = (),
) -> str:
    """An idempotent INSERT ... ON CONFLICT DO UPDATE over `columns`.

    `keep_existing` names columns an update must not overwrite with a value —
    ADR 0008's ingest-owned `rostlank` — while still filling one that is NULL.

    Column names are interpolated, not bound: they never come from input, only
    from the adapters' own allow-lists, which reject anything they do not own.
    """
    updatable = [c for c in columns if c not in conflict]
    placeholders = ", ".join(f"%({c})s" for c in columns)
    assignments = ", ".join(
        f"{c} = COALESCE({table}.{c}, EXCLUDED.{c})"
        if c in keep_existing
        else f"{c} = EXCLUDED.{c}"
        for c in updatable
    )
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(conflict)}) DO "
    )
    return sql + (f"UPDATE SET {assignments}" if updatable else "NOTHING")
