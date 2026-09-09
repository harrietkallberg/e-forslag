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
import sys
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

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


def repoint_files(files: Sequence[Mapping], public_url) -> list[dict] | None:
    """Return `files` with each mirrored entry's storage_url repointed, or None.

    None means nothing changed, so the caller can skip the UPDATE. Entries with
    no storage_path are provenance-only and are passed through untouched.
    """
    changed = False
    out: list[dict] = []
    for entry in files or []:
        entry = dict(entry)
        path = entry.get("storage_path")
        if path:
            new_url = public_url(path)
            if entry.get("storage_url") != new_url:
                entry["storage_url"] = new_url
                changed = True
        out.append(entry)
    return out if changed else None


# --------------------------------------------------------------------------
# The copy
# --------------------------------------------------------------------------


def copy_object(session, store, entry: Mapping, *, log=print) -> str:
    """Copy one mirrored attachment. Returns 'copied', 'present' or 'failed'."""
    key = entry["storage_path"]
    source = entry.get("storage_url")
    if not source:
        log(f"  no storage_url for {key}; skipped")
        return "failed"
    if store.exists(key):
        return "present"
    try:
        response = session.get(source, timeout=120)
        response.raise_for_status()
    except Exception as error:  # noqa: BLE001 - one bad object must not stop the run
        log(f"  download failed for {key}: {error}")
        return "failed"
    content_type = response.headers.get("content-type") or "application/octet-stream"
    try:
        store.upload(key, response.content, content_type=content_type)
    except Exception as error:  # noqa: BLE001
        log(f"  upload failed for {key}: {error}")
        return "failed"
    return "copied"


def migrate(conn, store, *, limit: int | None = None, dry_run: bool = False, log=print) -> Counts:
    import requests
    from psycopg.types.json import Json

    counts = Counts()
    session = requests.Session()

    with conn.cursor() as cur:
        cur.execute(MIRRORED_ROWS_SQL)
        rows = cur.fetchall()

    for row in _limited(rows, limit):
        counts.rows += 1
        files = row["files"] or []
        paths = storage_paths(files)
        counts.objects += len(paths)
        if dry_run:
            continue

        for entry in files:
            if not entry.get("storage_path"):
                continue
            outcome = copy_object(session, store, entry, log=log)
            if outcome == "copied":
                counts.copied += 1
            elif outcome == "present":
                counts.already_present += 1
            else:
                counts.failed += 1

        repointed = repoint_files(files, store.public_url)
        if repointed is not None:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE proposals SET files = %s"
                    " WHERE municipality_safe_name = %s AND matter_id = %s",
                    (Json(repointed), row["municipality_safe_name"], row["matter_id"]),
                )
            counts.rows_rewritten += 1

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
