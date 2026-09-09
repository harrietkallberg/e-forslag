"""
Off-platform backup of decision_mappings, committed to the repo.

Every row here is a human judgement about what one Kommun's raw label means,
and none of it can be re-scraped. Under ADR 0009 it is also load-bearing:
Status is a join onto this table, so losing it does not merely un-style
Förslag, it hides 5,847 of 7,579 from every visitor surface. Neon's free plan
retains six hours of history, which is not a recovery window for data that
exists in one place only.

So this writes a **tracked** file that a scheduled workflow commits
(`.github/workflows/backup-reference-data.yml`). Two things follow, and both
are the point:

  - the copy survives losing the Neon account, because it lives in git; and
  - `git log -p backend/backups/decision_mappings.json` becomes an audit trail
    of every mapping change, which is the only record of who decided what.

It used to write into `backend/data/`, which is gitignored, so the "backup in
the repo" the old docstring promised had never existed — the newest file was
five weeks stale and no run had ever committed anything.

There is no `generated_at` in the output. A timestamp that changes on every run
would produce a daily commit whose diff says nothing, and the trail is worth
more than the field: git records when each mapping actually changed.

`progress_num` is gone from the schema (ADR 0009) and so from this file. With
it went the wrapper object around each value — a mapping is now just
`raw_decision -> Status`, which is what makes the diff readable. The old
`uncategorized_raw_decisions` section is gone too: `standardized_decision` is
NOT NULL with a CHECK against the closed national set (ADR 0005), so an
uncategorized row can no longer be stored, let alone reported.

Usage (from backend/):
    python scripts/backup_decision_mappings.py [--output PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from etl.infra.db import connect, database_url, fetch, load_env

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BACKEND_DIR / "backups" / "decision_mappings.json"


def fetch_decision_mappings(conn) -> list[dict]:
    return fetch(
        conn,
        "SELECT municipality_safe_name, raw_decision, standardized_decision"
        " FROM decision_mappings"
        " ORDER BY municipality_safe_name, raw_decision",
    )


def build_backup(rows: list[dict]) -> dict:
    mappings: dict[str, dict[str, str]] = {}
    for row in rows:
        safe_name = row["municipality_safe_name"]
        mappings.setdefault(safe_name, {})[row["raw_decision"]] = row[
            "standardized_decision"
        ]
    return {"municipality_decision_mappings": mappings}


def write_backup(backup: dict, output_path: Path) -> None:
    # Sorted and newline-terminated so a diff shows what changed and nothing
    # else. The scheduled workflow commits only when this file actually moves.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(backup, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_PATH,
        help=f"Where to write the backup (default: {OUTPUT_PATH}).",
    )
    args = parser.parse_args()

    load_env()
    with connect(database_url()) as conn:
        rows = fetch_decision_mappings(conn)

    if not rows:
        # An empty read is far likelier to be a broken connection than a
        # deliberately emptied table, and replacing the only off-platform copy
        # of 191 human judgements with `{}` is the exact loss this script exists
        # to prevent. Fail loudly rather than commit the emptiness.
        raise SystemExit(
            "Refusing to overwrite the backup: decision_mappings came back empty."
        )

    backup = build_backup(rows)
    write_backup(backup, args.output)

    mappings = backup["municipality_decision_mappings"]
    print(
        f"Wrote {sum(len(v) for v in mappings.values())} raw-decision mappings"
        f" across {len(mappings)} municipalities to {args.output}"
    )


if __name__ == "__main__":
    main()
