"""Neon connection strings, read from the environment — never inlined.

Pooled vs direct matters on Neon (`neon-postgres`): the pooled hostname carries a
`-pooler` suffix and routes through PgBouncer in transaction mode, which cannot
hold session state. DDL and bulk loads take the direct connection.
"""

from __future__ import annotations

import os
from pathlib import Path

DIRECT_ENV = "DATABASE_URL_UNPOOLED"
POOLED_ENV = "DATABASE_URL"

PRODUCTION_BRANCH_ID = "br-muddy-band-b1apd9ov"


def repo_root() -> Path:
    # src/migration/neon_connection.py -> src/migration -> src -> backend -> repo
    return Path(__file__).resolve().parents[3]


def load_env() -> None:
    """Load `.env.local` from the repo root and from `backend/`, if present.

    Both files are gitignored. `.env.local` at the root holds the Neon strings;
    `backend/.env.local` holds the Supabase read credentials and the API secrets.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is a hard dependency
        return
    root = repo_root()
    load_dotenv(root / ".env.local")
    load_dotenv(root / "backend" / ".env.local")


def direct_url() -> str:
    """The direct (non-pooled) connection string. Use for DDL and bulk loads."""
    return _require(DIRECT_ENV)


def pooled_url() -> str:
    """The pooled connection string. Use for ordinary request traffic."""
    return _require(POOLED_ENV)


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"{name} is not set. It lives in the gitignored .env.local; "
            "never hardcode a connection string."
        )
    guard_not_production(value)
    return value


def guard_not_production(url: str) -> None:
    """Refuse the production branch.

    Applying the schema or the data migration to production is gated to a human
    (`docs/specs/neon-migration/README.md`). A Neon endpoint host does not name
    its branch, so this catches only the explicit form; it is a tripwire, not a
    security boundary.
    """
    if PRODUCTION_BRANCH_ID in url:
        raise RuntimeError(
            "Refusing to connect: this connection string names the production "
            "branch. Applying to production is gated to a human."
        )
