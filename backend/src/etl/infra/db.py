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

The production tripwire below is deliberately duplicated from
`migration.neon_connection` rather than imported. That package exists to move
the corpus off Supabase and is meant to be deleted with it (see the docstring
on `migration.supabase_to_neon.fetch_all`); the pipeline must not be holding
its hand when it goes.
"""

from __future__ import annotations

import os
from pathlib import Path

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


def connect(url: str | None = None):
    """Open an autocommit psycopg connection with dict rows.

    `dict_row` keeps every store returning the same `list[dict]` PostgREST did,
    so nothing downstream of the stores had to change shape.
    """
    import psycopg
    from psycopg.rows import dict_row

    url = url or database_url()
    guard_not_production(url)
    return psycopg.connect(url, autocommit=True, row_factory=dict_row)
