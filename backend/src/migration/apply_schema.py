"""Apply `backend/migrations/neon/*.sql` to a Neon branch.

The legacy Supabase series was applied by hand in a web console, which is how it
drifted from production in both directions and how two files ended up numbered
007. This runner removes both possibilities: filenames must carry a unique
number, every file runs in one transaction, and what ran is recorded in
`schema_migrations`.

Usage:
    python -m migration.apply_schema [--dry-run] [--database-url URL]
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from migration.neon_connection import direct_url, guard_not_production, load_env, repo_root

MIGRATIONS_DIRNAME = Path("backend") / "migrations" / "neon"
FILENAME_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")

CREATE_LEDGER = """
CREATE TABLE IF NOT EXISTS schema_migrations (
  version     TEXT PRIMARY KEY,
  filename    TEXT NOT NULL,
  applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


@dataclass(frozen=True)
class Migration:
    version: str
    filename: str
    path: Path


class MigrationError(RuntimeError):
    pass


def migrations_dir() -> Path:
    return repo_root() / MIGRATIONS_DIRNAME


def parse_migration_filenames(filenames: Iterable[str]) -> list[tuple[str, str]]:
    """Validate filenames and return (version, filename), ordered.

    Raises on a name that does not match `NNNN_snake_case.sql` and on two files
    claiming the same number — the collision the legacy 007 pair has.
    """
    parsed: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for filename in sorted(filenames):
        match = FILENAME_RE.match(filename)
        if not match:
            raise MigrationError(
                f"{filename!r} is not a migration filename. "
                "Expected NNNN_snake_case.sql, e.g. 0002_add_sync_runs.sql."
            )
        version = match.group(1)
        if version in seen:
            raise MigrationError(
                f"Duplicate migration number {version}: {seen[version]!r} and "
                f"{filename!r}. Numbers must be unique."
            )
        seen[version] = filename
        parsed.append((version, filename))
    return parsed


def pending(all_migrations: Sequence[tuple[str, str]], applied: Iterable[str]) -> list[tuple[str, str]]:
    """Migrations not yet recorded in the ledger, in order."""
    done = set(applied)
    return [entry for entry in all_migrations if entry[0] not in done]


def discover(directory: Path | None = None) -> list[Migration]:
    directory = directory or migrations_dir()
    if not directory.is_dir():
        raise MigrationError(f"No migrations directory at {directory}")
    names = [p.name for p in directory.iterdir() if p.is_file()]
    return [
        Migration(version=version, filename=filename, path=directory / filename)
        for version, filename in parse_migration_filenames(names)
    ]


def applied_versions(conn, *, create_ledger: bool = True) -> list[str]:
    """Versions already recorded. Reads without writing when create_ledger is off."""
    with conn.cursor() as cur:
        if create_ledger:
            cur.execute(CREATE_LEDGER)
        else:
            cur.execute("SELECT to_regclass('public.schema_migrations')")
            if cur.fetchone()[0] is None:
                return []
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        return [row[0] for row in cur.fetchall()]


def apply_all(conn, directory: Path | None = None, *, dry_run: bool = False) -> list[Migration]:
    """Apply every pending migration. Returns the ones applied (or pending, on a dry run)."""
    found = discover(directory)
    already = applied_versions(conn, create_ledger=not dry_run)
    todo = [m for m in found if m.version not in set(already)]
    if dry_run:
        conn.rollback()
        return todo
    conn.commit()

    for migration in todo:
        sql = migration.path.read_text(encoding="utf-8")
        with conn.cursor() as cur:
            cur.execute(sql)
            cur.execute(
                "INSERT INTO schema_migrations (version, filename) VALUES (%s, %s)",
                (migration.version, migration.filename),
            )
        conn.commit()
    return todo


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply Neon schema migrations.")
    parser.add_argument("--dry-run", action="store_true", help="List pending migrations only.")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Direct (non-pooled) connection string. Defaults to DATABASE_URL_UNPOOLED.",
    )
    args = parser.parse_args(argv)

    load_env()
    url = args.database_url or direct_url()
    guard_not_production(url)

    import psycopg

    with psycopg.connect(url) as conn:
        applied = apply_all(conn, dry_run=args.dry_run)

    if args.dry_run:
        if not applied:
            print("Up to date; nothing pending.")
        for migration in applied:
            print(f"pending  {migration.filename}")
        return 0

    if not applied:
        print("Up to date; nothing to apply.")
    for migration in applied:
        print(f"applied  {migration.filename}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
