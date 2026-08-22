"""
Periodic integrity check: for each in_system municipality, verify that every
raw_decision on its finished proposals (voting_active = false, raw_decision
IS NOT NULL) has a matching row in decision_mappings. Writes the result back
onto municipalities.missing_decision_map:

  - True  -> municipality is in_system AND has at least one raw_decision on
             a finished proposal with no row in decision_mappings.
  - False -> everything else (in_system with full coverage, or not
             in_system at all).

This script only marks the problem — it does not fix it. Run
scripts/fix_decision_mappings.py (separate, interactive, run-locally script)
to categorize what's missing.

Assumed schema:
  - municipalities: safe_name, in_system, missing_decision_map (bool)
  - proposals: municipality_safe_name, raw_decision, voting_active
  - decision_mappings: municipality_safe_name, raw_decision

Unlike scripts/backup_municipality_urls.py, this one IS meant to run
unattended on a schedule, so it belongs next to sync_proposals.py and
embed_classify_proposals.py under etl/jobs/ rather than in scripts/ — registered
as the `check-decision-mappings` console script in pyproject.toml (same pattern
as `etl-sync` and `etl-embed`). Env loading goes through
etl.infra.settings.load_env(), which locates .env/.env.local by walking up
from wherever it's called rather than a hardcoded relative path, so exact
file depth doesn't matter. It only needs SUPABASE_URL and
SUPABASE_SERVICE_ROLE_KEY in the environment — the other two vars
load_env()'s sibling get_settings() would require (GOTEBORG_API_KEY,
AI_GATEWAY_API_KEY) aren't needed here, hence calling load_env() directly
rather than going through get_settings().

Each read uses explicit range()-based pagination so Supabase's default
approximately 1,000-row response limit cannot hide missing decision mappings.

Usage (from backend/):
    check-decision-mappings [--fail-on-missing]              # after `pip install -e .`
    python check_decision_mappings.py [--fail-on-missing] # direct invocation
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

from etl.infra.settings import load_env
from etl.infra.supabase_client import create_service_client
from etl.transform.decision_mapping import unknown_national_status


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


def _fetch_all_pages(build_query, *, page_size: int = 1000) -> list[dict]:
    rows: list[dict] = []
    start = 0
    while True:
        response = build_query().range(start, start + page_size - 1).execute()
        page = list(response.data or [])
        rows.extend(page)
        if len(page) < page_size:
            return rows
        start += page_size


def fetch_municipalities(supabase) -> list[dict]:
    return _fetch_all_pages(
        lambda: supabase.table("municipalities").select(
            "safe_name, in_system, missing_decision_map"
        ).order("safe_name")
    )


def fetch_finished_proposal_decisions(supabase) -> list[dict]:
    return _fetch_all_pages(
        lambda: supabase.table("proposals")
        .select("municipality_safe_name, raw_decision")
        .eq("voting_active", False)
        .not_.is_("raw_decision", "null")
        .order("municipality_safe_name")
        .order("matter_id")
    )


def fetch_decision_mappings(supabase) -> list[dict]:
    return _fetch_all_pages(
        lambda: supabase.table("decision_mappings").select(
            "municipality_safe_name, raw_decision, standardized_decision"
        ).order("municipality_safe_name").order("raw_decision")
    )


def compute_missing_map(
    municipalities: list[dict],
    finished_decisions: list[dict],
    decision_mappings: list[dict],
) -> dict[str, bool]:
    finished_raw_by_muni: dict[str, set[str]] = defaultdict(set)
    for row in finished_decisions:
        finished_raw_by_muni[row["municipality_safe_name"]].add(row["raw_decision"])

    mapped_raw_by_muni: dict[str, set[str]] = defaultdict(set)
    for row in decision_mappings:
        mapped_raw_by_muni[row["municipality_safe_name"]].add(row["raw_decision"])

    result: dict[str, bool] = {}
    for muni in municipalities:
        safe_name = muni["safe_name"]
        if not muni.get("in_system"):
            result[safe_name] = False
            continue
        missing = finished_raw_by_muni.get(safe_name, set()) - mapped_raw_by_muni.get(
            safe_name, set()
        )
        result[safe_name] = bool(missing)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fail-on-missing",
        action="store_true",
        help="Exit with a non-zero status if any municipality ends up flagged (for cron alerting).",
    )
    args = parser.parse_args()

    load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )

    municipalities = fetch_municipalities(supabase)
    finished_decisions = fetch_finished_proposal_decisions(supabase)
    decision_mappings = fetch_decision_mappings(supabase)

    computed = compute_missing_map(municipalities, finished_decisions, decision_mappings)

    newly_flagged: list[str] = []
    newly_cleared: list[str] = []
    for muni in municipalities:
        safe_name = muni["safe_name"]
        new_value = computed[safe_name]
        old_value = bool(muni.get("missing_decision_map"))
        if new_value == old_value:
            continue
        supabase.table("municipalities").update(
            {"missing_decision_map": new_value}
        ).eq("safe_name", safe_name).execute()
        (newly_flagged if new_value else newly_cleared).append(safe_name)

    still_flagged = sorted(name for name, v in computed.items() if v)
    unknown_status = sorted(unknown_national_status(decision_mappings))

    print(f"Checked {len(municipalities)} municipalities.")
    print(f"Currently flagged (missing_decision_map = true): {len(still_flagged)}")
    if still_flagged:
        print("  " + ", ".join(still_flagged))
    if newly_flagged:
        print(f"Newly flagged this run: {', '.join(sorted(newly_flagged))}")
    if newly_cleared:
        print(f"Newly cleared this run: {', '.join(sorted(newly_cleared))}")
    if unknown_status:
        print(
            "WARNING: decision_mappings uses Status names outside the national set: "
            + ", ".join(unknown_status)
        )

    if args.fail_on_missing and (still_flagged or unknown_status):
        sys.exit(1)


if __name__ == "__main__":
    main()
