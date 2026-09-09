"""
Off-platform backup of each Ansluten kommun's feed configuration.

base_url, the feed service number, and Tröskel are operator-entered: nothing
re-derives them from a source, so like decision_mappings they exist in one
place only, and Neon's free plan retains six hours of history. This writes a
**tracked** file that a scheduled workflow commits
(`.github/workflows/backup-reference-data.yml`), so the copy survives losing
the Neon account and `git log -p` shows when a Kommun's configuration changed.

It used to write into `backend/data/`, which is gitignored, so the "backup in
the repo" the old docstring promised had never existed.

There is no `generated_at` in the output, for the reason given at more length
in `backup_decision_mappings.py`: a field that changes on every run turns the
audit trail into noise, and git already records when.

`voting_threshold_manually_verified` is a flag, not a guarantee — it records
that *someone* confirmed the Tröskel at some point (ADR 0010), not that this
backup re-checked it against the Kommun's current policy.

Usage (from backend/):
    python scripts/backup_municipality_urls.py [--output PATH]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from etl.infra.db import connect, database_url, fetch, load_env
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME

# service number = the numeric id embedded in the feed URL, e.g. the 1274 in
# https://sjalvservice.gavle.se/forslag/activedata/1274
SERVICE_NUMBER_RE = re.compile(r"/(?:activedata|archiveddata)/(\d+)")

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BACKEND_DIR / "backups" / "municipality_urls.json"


def fetch_in_system_municipalities(conn) -> list[dict]:
    return fetch(
        conn,
        "SELECT safe_name, proper_name, base_url, active_url, archived_url,"
        " voting_threshold, voting_threshold_manually_verified"
        " FROM municipalities WHERE in_system ORDER BY safe_name",
    )


def extract_service_number(row: dict) -> str | None:
    feed = row.get("active_url") or row.get("archived_url") or ""
    match = SERVICE_NUMBER_RE.search(feed)
    return match.group(1) if match else None


def build_backup(rows: list[dict]) -> dict:
    municipalities: dict[str, dict] = {}
    unresolved: list[str] = []

    for row in rows:
        safe_name = row["safe_name"]
        is_goteborg = safe_name == GBG_MUNICIPALITY_SAFE_NAME
        service_number = None if is_goteborg else extract_service_number(row)

        if not is_goteborg and service_number is None:
            unresolved.append(safe_name)

        municipalities[safe_name] = {
            "proper_name": row.get("proper_name"),
            "provider": "api" if is_goteborg else "url",
            "base_url": None if is_goteborg else row.get("base_url"),
            "service_number": service_number,
            "voting_threshold": row.get("voting_threshold"),
            "voting_threshold_manually_verified": row.get(
                "voting_threshold_manually_verified"
            ),
        }

    return {
        "municipalities": municipalities,
        "unresolved_safe_names": sorted(unresolved),
    }


def write_backup(backup: dict, output_path: Path) -> None:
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
        rows = fetch_in_system_municipalities(conn)

    if not rows:
        # See the same guard in backup_decision_mappings.py: an empty read is a
        # broken connection far more often than an emptied table.
        raise SystemExit(
            "Refusing to overwrite the backup: no in_system municipalities came back."
        )

    backup = build_backup(rows)
    write_backup(backup, args.output)

    print(f"Wrote {len(backup['municipalities'])} municipalities to {args.output}")
    if backup["unresolved_safe_names"]:
        print(
            "WARNING: could not extract a service number for: "
            + ", ".join(backup["unresolved_safe_names"])
        )


if __name__ == "__main__":
    main()
