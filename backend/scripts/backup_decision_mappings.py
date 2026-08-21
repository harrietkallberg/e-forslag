"""
Disaster-recovery backup: dump the raw_decision -> standardized_decision
mapping per municipality to a JSON file in the repo.

Supabase is the only place this data lives right now (decision_mappings
table). This script is NOT part of the daily pipeline and nothing reads its
output back in — it exists purely so a Supabase mishap has a recovery path.
Run it locally whenever the decision mapping changes, and commit the
resulting file.

Assumed decision_mappings columns: municipality_safe_name, raw_decision,
standardized_decision, progress_num. If the real column names differ,
adjust the .select(...) call and build_backup() below accordingly.

standardized_decision may be NULL/empty for raw decisions that haven't been
categorized yet. Those rows are still included in the main mapping (with
standardized_decision: null) rather than dropped, and are additionally
echoed into "uncategorized_raw_decisions" per municipality so they're easy
to spot at a glance without having to scan every mapping.

Usage (from backend/):
    python scripts/backup_decision_mappings.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from etl.infra.supabase_client import create_service_client

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BACKEND_DIR / "data" / "decision_mappings_backup.json"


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


def build_backup(rows: list[dict]) -> dict:
    mappings: dict[str, dict] = {}
    uncategorized: dict[str, list[str]] = {}

    for row in rows:
        safe_name = row["municipality_safe_name"]
        raw_decision = row["raw_decision"]
        standardized_decision = row.get("standardized_decision") or None
        progress_num = row.get("progress_num")

        mappings.setdefault(safe_name, {})[raw_decision] = {
            "standardized_decision": standardized_decision,
            "progress_num": progress_num,
        }

        if not standardized_decision:
            uncategorized.setdefault(safe_name, []).append(raw_decision)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "municipality_decision_mappings": mappings,
        "uncategorized_raw_decisions": uncategorized,
    }


def main() -> None:
    _load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )

    resp = (
        supabase.table("decision_mappings")
        .select(
            "municipality_safe_name, raw_decision, standardized_decision, progress_num"
        )
        .execute()
    )
    rows = resp.data or []
    if not rows:
        print("WARNING: No decision mappings returned — refusing to overwrite backup.")
        return

    backup = build_backup(rows)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2, sort_keys=True)

    total_mappings = sum(
        len(v) for v in backup["municipality_decision_mappings"].values()
    )
    total_uncategorized = sum(
        len(v) for v in backup["uncategorized_raw_decisions"].values()
    )
    print(
        f"Wrote {total_mappings} raw-decision mappings across "
        f"{len(backup['municipality_decision_mappings'])} municipalities to {OUTPUT_PATH}"
    )
    if total_uncategorized:
        print(f"WARNING: {total_uncategorized} raw decisions have no standardized_decision yet:")
        for safe_name, decisions in backup["uncategorized_raw_decisions"].items():
            print(f"    - {safe_name}: {', '.join(decisions)}")


if __name__ == "__main__":
    main()