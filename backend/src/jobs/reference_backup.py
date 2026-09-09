"""The shape both reference-data backups share: read, refuse nothing, write, report.

`scripts/backup_decision_mappings.py` and `scripts/backup_municipality_urls.py`
differ in three things — which rows they read, what document they build, and
what they print. Everything around that was the same in both: load the
gitignored env, open one Neon connection, refuse to overwrite the file with an
empty read, serialize identically, print a line. Two copies of that meant two
places to fix a wrong exit code or a missing guard, and the copy nobody
remembered would fail at 08:00 UTC.

The serialization is not incidental either. ADR 0009 asks for these files
partly so `git log -p backend/backups/` is an audit trail of changes to data
nobody can re-scrape, and that only works if an unchanged export produces a
byte-identical file: sorted keys, a fixed indent, UTF-8 left unescaped so
Swedish labels stay readable in a diff, a trailing newline, and no timestamp
anywhere.

It lives in `jobs` rather than beside the two scripts because a module in
`backend/scripts/` is only importable when `backend/scripts/` happens to be on
`sys.path` — true when the workflow runs `python scripts/backup_x.py`, and
otherwise only by a test putting it there. `jobs` is published by
`pip install -e .`, so this resolves the same way in both.

The two entry points stay in `backend/scripts/` because that is where the
workflow invokes them, but they are scheduled jobs now rather than the
run-it-by-hand scripts their old docstrings described.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Sequence

from etl.infra.db import connect, database_url, load_env


def write_backup(backup: dict, output_path: Path) -> None:
    """Serialize one backup document to disk, the same way every time."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(backup, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def save_backup(
    rows: Sequence[dict],
    *,
    build_backup: Callable[[Sequence[dict]], dict],
    output_path: Path,
    empty_read_message: str,
    describe: Callable[[dict], str],
) -> None:
    """Turn rows into the tracked file, or fail without touching it.

    The empty-read guard is the reason this is one function rather than a
    convention: an empty read is far likelier to be a broken connection than a
    deliberately emptied table, and replacing the only off-platform copy of
    unrecoverable data with `{}` is the exact loss these backups exist to
    prevent. `SystemExit` with a message fails the workflow step loudly and
    leaves the committed file exactly as it was.

    Split from `run_backup` so the guard can be tested without a database —
    which is where it would otherwise never be exercised, since CI has no Neon
    credentials and this is the branch that matters most when it fires.
    """
    if not rows:
        raise SystemExit(empty_read_message)

    backup = build_backup(rows)
    write_backup(backup, output_path)
    print(describe(backup))


def run_backup(
    *,
    fetch_rows: Callable[[Any], Sequence[dict]],
    build_backup: Callable[[Sequence[dict]], dict],
    output_path: Path,
    empty_read_message: str,
    describe: Callable[[dict], str],
) -> None:
    """Export one table to a tracked file: read Neon, then `save_backup`."""
    load_env()
    with connect(database_url()) as conn:
        rows = fetch_rows(conn)

    save_backup(
        rows,
        build_backup=build_backup,
        output_path=output_path,
        empty_read_message=empty_read_message,
        describe=describe,
    )
