"""How a reference-data backup is written to disk.

Shared by `backup_decision_mappings.py` and `backup_municipality_urls.py`. The
format is not incidental: ADR 0009 asks for these files partly so that
`git log -p backend/backups/` is an audit trail of changes to data nobody can
re-scrape, and that only works if an unchanged export produces an identical
file. Sorted keys, a fixed indent, UTF-8 kept unescaped so Swedish labels stay
readable in a diff, and a trailing newline. Neither file carries a timestamp,
for the same reason.

One copy rather than two, so the two backups cannot drift into different
formats and start producing spurious diffs independently of each other.
"""

from __future__ import annotations

import json
from pathlib import Path


def write_backup(backup: dict, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(backup, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
