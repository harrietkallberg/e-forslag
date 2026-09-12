"""A throwaway Postgres schema with the committed migration applied.

Anything that tests SQL — the view, the ETL adapters, the jobs' readers — needs
the same three steps: connect to the dev branch, create a schema nobody else is
using, run `backend/migrations/neon/*.sql` into it in order. Doing that once
here keeps the test files from drifting apart on how they set up. The file list
comes from `migration.apply_schema.discover`, so a new migration reaches these
tests by existing; `migration.apply_schema` remains the thing that applies the
series to a real branch, ledger and all.

**Every database test is opt-in, and refuses production.** These tests create,
migrate, seed and drop schemas, so they must only ever touch a Neon dev branch.
`.env.local` cannot be trusted to say which branch that is: in the main
checkout the root `.env.local` points at production. So:

  * a plain `npm run test:aggregation` (or `pytest`) skips every one of them,
    whatever `.env.local` points at. They run only when the command itself sets
    `RUN_NEON_TESTS=1`; a value that any `.env.local` defines is ignored;
  * once opted in, they raise — at import, before anything can connect —
    unless `NEON_BRANCH` names a branch other than `production`. The
    connection string's production tripwire (`guard_not_production`) stays as
    a second check; a Neon host does not name its branch, so it rarely fires.

CI has no credentials and never opts in. To run them against a dev branch,
with `.env.local` pointing at it and `NEON_BRANCH` naming it:

    cd backend
    RUN_NEON_TESTS=1 npm run test:aggregation
    # PowerShell: $env:RUN_NEON_TESTS = '1'; npm run test:aggregation

The Node guard for the decision preview
(`api/lib/opsDecisionStore.neon.test.js`) follows the same two rules.
"""

from __future__ import annotations

import os
import unittest
import uuid
from pathlib import Path

from etl.infra.db import guard_not_production, load_env

RUN_NEON_TESTS = "RUN_NEON_TESTS"
NEON_BRANCH = "NEON_BRANCH"

# The files `load_env` reads. They point at whatever branch the checkout uses —
# production, in the main checkout — so they must never switch these tests on.
_ENV_FILES = (
    Path(__file__).resolve().parents[2] / ".env.local",
    Path(__file__).resolve().parents[1] / ".env.local",
)


def _opted_in() -> bool:
    """Whether the command running the tests asked for them: RUN_NEON_TESTS=1.

    Only the command's own environment counts. Other test modules load
    `.env.local` as they are imported, so by the time this runs a value may
    already have been copied out of a file; a value any `.env.local` defines is
    therefore ignored rather than trusted.
    """
    if os.environ.get(RUN_NEON_TESTS) != "1":
        return False
    from dotenv import dotenv_values

    return not any(
        RUN_NEON_TESTS in dotenv_values(path) for path in _ENV_FILES if path.is_file()
    )


OPTED_IN = _opted_in()

load_env()

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - psycopg is a hard dependency
    psycopg = None
    dict_row = None

DATABASE_URL = os.environ.get("DATABASE_URL_UNPOOLED")

SKIP_REASON = "needs psycopg and DATABASE_URL_UNPOOLED (a Neon dev branch)"
OPT_IN_REASON = (
    f"opt-in: set {RUN_NEON_TESTS}=1 on the command, with .env.local on a Neon"
    f" dev branch named in {NEON_BRANCH}"
)


def require_dev_branch(*urls: str) -> None:
    """Refuse, loudly, to touch anything but a named Neon dev branch.

    Raises rather than skips: someone who opted in and is pointed at production
    must hear so. `NEON_BRANCH` is the check that fires — every `.env.local` in
    this setup names its branch — and `guard_not_production` stays as a second,
    weaker check on each connection string given.
    """
    branch = (os.environ.get(NEON_BRANCH) or "").strip()
    if not branch or branch.lower() == "production":
        raise RuntimeError(
            f"Refusing to run database tests: {NEON_BRANCH} is {branch or 'unset'}."
            f" Point .env.local at a Neon dev branch and name it in {NEON_BRANCH}."
        )
    for url in urls:
        if url:
            guard_not_production(url)


def needs_neon(available: bool, reason: str):
    """Class decorator for every test that reaches a Neon database.

    Skips unless the command opted in (RUN_NEON_TESTS=1). Once opted in it
    refuses — at import, before anything can connect — unless NEON_BRANCH names
    a dev branch, and then skips only if what the class needs (`available`) is
    missing.
    """

    def decorate(cls):
        if not OPTED_IN:
            return unittest.skip(OPT_IN_REASON)(cls)
        require_dev_branch()
        if not available:
            return unittest.skip(reason)(cls)
        return cls

    return decorate


def needs_database(cls):
    """Class decorator: opted in, on a dev branch, with a direct connection string."""
    return needs_neon(psycopg is not None and bool(DATABASE_URL), SKIP_REASON)(cls)


def connect_to_temporary_schema(prefix: str = "test"):
    """Open an autocommit connection whose search_path is a fresh, empty schema.

    Returns (connection, schema name). The caller drops the schema in
    tearDownClass; nothing here writes outside it.

    `tests/migration/test_proposals_public_view.py` predates this helper and
    still sets its schema up by hand: it reads rows positionally and commits
    explicitly, so adopting this would mean rewriting its assertions for no gain.
    """
    from migration.apply_schema import discover

    require_dev_branch(DATABASE_URL)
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
