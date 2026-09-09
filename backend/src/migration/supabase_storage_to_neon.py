"""Copy the mirrored Bifogade filer from Supabase Storage into Neon Object Storage.

The companion to `migration.supabase_to_neon`, which moved the rows. ADR 0007
moves the bucket too, so that objects branch with the database and a branched
proposal row's `storage_url` still resolves — which it cannot do while the URL
names a Supabase project that is about to be turned off.

**Only the objects that were actually mirrored move.** `proposals.files` holds
2,243 attachment entries, of which 129 carry a `storage_path`; the rest are
provenance only — a name and the Kommun's own URL — because Bifogade filer are
mirrored only while a Förslag is Röstning pågår. Fetching the missing 2,114 from
the Kommuner is a separate backlog (issue #95) and deliberately not done here.

`storage_path` is carried across unchanged, so the key a Förslag names is the
key in the new bucket; only `storage_url` is rewritten. Re-runnable: an object
already present is skipped, and the rewrite is idempotent.

Reads from Supabase are anonymous GETs of the public bucket URL already stored
in the row — read-only, and no Supabase credential is needed.

Usage:
    python -m migration.supabase_storage_to_neon [--dry-run] [--limit N]
                                                 [--database-url URL]
"""

from __future__ import annotations

import argparse
import enum
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Any, Collection, Iterable, Mapping, Sequence

from migration.neon_connection import direct_url, guard_not_production, load_env

# Every Förslag with at least one mirrored attachment. `files` is a JSONB array
# whose entries carry storage_path only while the mirror exists.
MIRRORED_ROWS_SQL = """
SELECT municipality_safe_name, matter_id, files
  FROM proposals
 WHERE files IS NOT NULL
   AND EXISTS (
         SELECT 1 FROM jsonb_array_elements(files) AS f
          WHERE f ? 'storage_path' AND f ->> 'storage_path' IS NOT NULL
       )
 ORDER BY municipality_safe_name, matter_id
"""


class Outcome(enum.Enum):
    """What became of one mirrored attachment."""

    COPIED = "copied"
    PRESENT = "present"
    FAILED = "failed"


@dataclass
class Counts:
    rows: int = 0
    objects: int = 0
    copied: int = 0
    already_present: int = 0
    failed: int = 0
    rows_rewritten: int = 0


# --------------------------------------------------------------------------
# The transform. Pure, so it can be tested without a bucket at either end.
# --------------------------------------------------------------------------


def storage_paths(files: Sequence[Mapping]) -> list[str]:
    return [
        entry["storage_path"]
        for entry in files or []
        if entry.get("storage_path")
    ]


def repoint_files(
    files: Sequence[Mapping],
    public_url,
    *,
    moved: Collection[str] | None = None,
) -> list[dict] | None:
    """Return `files` with each moved entry's storage_url repointed, or None.

    None means nothing changed, so the caller can skip the UPDATE. Entries with
    no storage_path are provenance-only and are passed through untouched.

    `moved` names the keys that are demonstrably in the new bucket. An object
    whose copy failed keeps its Supabase URL: that link still works today and
    is the only record of where the bytes are, so overwriting it would make a
    failed copy unrecoverable the moment the Supabase project is turned off.
    None repoints everything, which only a caller that moved everything may ask
    for.
    """
    changed = False
    out: list[dict] = []
    for entry in files or []:
        entry = dict(entry)
        path = entry.get("storage_path")
        if path and (moved is None or path in moved):
            new_url = public_url(path)
            if entry.get("storage_url") != new_url:
                entry["storage_url"] = new_url
                changed = True
        out.append(entry)
    return out if changed else None


# --------------------------------------------------------------------------
# The copy
# --------------------------------------------------------------------------


def copy_object(session, store, entry: Mapping, *, log=print) -> Outcome:
    """Copy one mirrored attachment into the Neon bucket."""
    key = entry["storage_path"]
    source = entry.get("storage_url")
    if not source:
        log(f"  no storage_url for {key}; skipped")
        return Outcome.FAILED
    if store.exists(key):
        return Outcome.PRESENT
    try:
        response = session.get(source, timeout=120)
        response.raise_for_status()
    except Exception as error:  # noqa: BLE001 - one bad object must not stop the run
        log(f"  download failed for {key}: {error}")
        return Outcome.FAILED
    content_type = response.headers.get("content-type") or "application/octet-stream"
    try:
        store.upload(key, response.content, content_type=content_type)
    except Exception as error:  # noqa: BLE001
        log(f"  upload failed for {key}: {error}")
        return Outcome.FAILED
    return Outcome.COPIED


def migrate(conn, store, *, limit: int | None = None, dry_run: bool = False, log=print) -> Counts:
    import requests
    from psycopg.types.json import Json

    counts = Counts()
    outcomes: Counter = Counter()
    session = requests.Session()

    with conn.cursor() as cur:
        cur.execute(MIRRORED_ROWS_SQL)
        rows = cur.fetchall()

    for row in _limited(rows, limit):
        counts.rows += 1
        files = row["files"] or []
        counts.objects += len(storage_paths(files))
        if dry_run:
            continue

        moved: set[str] = set()
        for entry in files:
            key = entry.get("storage_path")
            if not key:
                continue
            outcome = copy_object(session, store, entry, log=log)
            outcomes[outcome] += 1
            if outcome is not Outcome.FAILED:
                moved.add(key)

        # Only what is demonstrably in the new bucket gets its URL rewritten.
        repointed = repoint_files(files, store.public_url, moved=moved)
        if repointed is not None:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE proposals SET files = %s"
                    " WHERE municipality_safe_name = %s AND matter_id = %s",
                    (Json(repointed), row["municipality_safe_name"], row["matter_id"]),
                )
            counts.rows_rewritten += 1

    counts.copied = outcomes[Outcome.COPIED]
    counts.already_present = outcomes[Outcome.PRESENT]
    counts.failed = outcomes[Outcome.FAILED]
    return counts


def _limited(rows: Iterable[Any], limit: int | None) -> Iterable[Any]:
    if limit is None:
        return rows
    return list(rows)[:limit]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy mirrored attachments from Supabase Storage into Neon Object Storage."
    )
    parser.add_argument("--dry-run", action="store_true", help="Count what would move; copy nothing.")
    parser.add_argument("--limit", type=int, default=None, help="Stop after N Förslag.")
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
    from psycopg.rows import dict_row

    from etl.infra.storage_client import create_object_store

    store = create_object_store()

    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        counts = migrate(conn, store, limit=args.limit, dry_run=args.dry_run)

    print(f"Förslag with mirrored attachments: {counts.rows}")
    print(f"Mirrored objects found:            {counts.objects}")
    if args.dry_run:
        print("Dry run; nothing copied.")
        return 0
    print(f"  copied:                          {counts.copied}")
    print(f"  already in the bucket:           {counts.already_present}")
    print(f"  failed:                          {counts.failed}")
    print(f"Rows repointed to the new bucket:  {counts.rows_rewritten}")
    return 1 if counts.failed else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
