"""A throwaway Postgres schema with the committed migration applied.

Anything that tests SQL — the view, the ETL adapters, the jobs' readers — needs
the same three steps: connect to the dev branch, create a schema nobody else is
using, run `backend/migrations/neon/*.sql` into it in order. Doing that once
here keeps the test files from drifting apart on how they set up. The file list
comes from `migration.apply_schema.discover`, so a new migration reaches these
tests by existing; `migration.apply_schema` remains the thing that applies the
series to a real branch, ledger and all.

Every user of this skips when DATABASE_URL_UNPOOLED is absent, which is the case
in CI: the Neon branch credentials are gitignored and the suite must pass
without them.
"""

from __future__ import annotations

import os
import unittest
import uuid

from etl.infra.db import guard_not_production, load_env

load_env()

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - psycopg is a hard dependency
    psycopg = None
    dict_row = None

DATABASE_URL = os.environ.get("DATABASE_URL_UNPOOLED")

SKIP_REASON = "needs psycopg and DATABASE_URL_UNPOOLED (a Neon dev branch)"


def needs_database(cls):
    """Class decorator: skip unless a dev-branch connection string is present."""
    return unittest.skipIf(psycopg is None or not DATABASE_URL, SKIP_REASON)(cls)


def connect_to_temporary_schema(prefix: str = "test"):
    """Open an autocommit connection whose search_path is a fresh, empty schema.

    Returns (connection, schema name). The caller drops the schema in
    tearDownClass; nothing here writes outside it.

    `tests/migration/test_proposals_public_view.py` predates this helper and
    still sets its schema up by hand: it reads rows positionally and commits
    explicitly, so adopting this would mean rewriting its assertions for no gain.
    """
    from migration.apply_schema import discover

    guard_not_production(DATABASE_URL)
    schema = f"{prefix}_{uuid.uuid4().hex[:12]}"
    conn = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
    with conn.cursor() as cur:
        cur.execute(f'CREATE SCHEMA "{schema}"')
        cur.execute(f'SET search_path TO "{schema}"')
        for migration in discover():
            cur.execute(migration.path.read_text(encoding="utf-8"))
    return conn, schema


def drop_schema(conn, schema: str) -> None:
    with conn.cursor() as cur:
        cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    conn.close()
