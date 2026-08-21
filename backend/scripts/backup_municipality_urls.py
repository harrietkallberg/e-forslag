"""
Disaster-recovery backup: dump base_url + feed service number + voting
threshold per municipality to a JSON file in the repo.

Supabase is the only place this data lives right now (municipalities.base_url /
active_url / archived_url / voting_threshold). This script is NOT part of the
daily pipeline and nothing reads its output back in — it exists purely so a
Supabase mishap has a recovery path. Run it locally whenever municipality
config changes, and commit the resulting file.

voting_threshold_manually_verified is included as a flag, not a guarantee —
it records whether *someone* verified the threshold at some point, not that
this backup itself was re-checked against the kommun's current policy.

Usage (from backend/):
    python scripts/backup_municipality_urls.py
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
import os

from etl.infra.supabase_client import create_service_client
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME

# service number = the numeric id embedded in the feed URL, e.g. the 1274 in
# https://sjalvservice.gavle.se/forslag/activedata/1274
SERVICE_NUMBER_RE = re.compile(r"/(?:activedata|archiveddata)/(\d+)")

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BACKEND_DIR / "data" / "municipality_urls_backup.json"


def _load_env() -> None:
    env_local = BACKEND_DIR / ".env.local"
    env = BACKEND_DIR / ".env"
    if env_local.exists():
        load_dotenv(env_local)
    elif env.exists():
        load_dotenv(env)


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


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
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "municipalities": municipalities,
        "unresolved_safe_names": unresolved,
    }


def main() -> None:
    _load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )

    resp = (
        supabase.table("municipalities")
        .select(
            "safe_name, proper_name, base_url, active_url, archived_url, "
            "voting_threshold, voting_threshold_manually_verified"
        )
        .eq("in_system", True)
        .execute()
    )
    rows = resp.data or []
    if not rows:
        print("WARNING: No in_system municipalities returned — refusing to overwrite backup.")
        return

    backup = build_backup(rows)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f"Wrote {len(backup['municipalities'])} municipalities to {OUTPUT_PATH}")
    if backup["unresolved_safe_names"]:
        print(
            "WARNING: Could not extract a service number for: "
            + ", ".join(backup["unresolved_safe_names"])
        )


if __name__ == "__main__":
    main()