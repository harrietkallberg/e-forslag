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
    python scripts/backup_municipality_urls.py
"""

from __future__ import annotations

import re
from pathlib import Path

from etl.infra.db import fetch
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME
from jobs.reference_backup import run_backup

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


def describe(backup: dict) -> str:
    lines = [f"Wrote {len(backup['municipalities'])} municipalities to {OUTPUT_PATH}"]
    if backup["unresolved_safe_names"]:
        lines.append(
            "WARNING: could not extract a service number for: "
            + ", ".join(backup["unresolved_safe_names"])
        )
    return "\n".join(lines)


def main() -> None:
    run_backup(
        fetch_rows=fetch_in_system_municipalities,
        build_backup=build_backup,
        output_path=OUTPUT_PATH,
        # The same guard as backup_decision_mappings.py, for the same reason: an
        # empty read is a broken connection far more often than an emptied table.
        empty_read_message=(
            "Refusing to overwrite the backup: no in_system municipalities came back."
        ),
        describe=describe,
    )


if __name__ == "__main__":
    main()
