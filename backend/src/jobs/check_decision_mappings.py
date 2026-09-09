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
as `etl-sync` and `etl-embed`). Env loading goes through etl.infra.db.load_env(),
so all it needs in the environment is DATABASE_URL, which lives in the
gitignored .env.local.

The reads used to page explicitly, because PostgREST capped a response at about
1,000 rows and a silent truncation here would hide missing decision mappings.
SQL has no such cap (ADR 0007), so each read is one statement again.

Usage (from backend/):
    check-decision-mappings [--fail-on-missing]              # after `pip install -e .`
    python check_decision_mappings.py [--fail-on-missing] # direct invocation
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict

from etl.infra.db import connect, database_url, load_env
from etl.transform.decision_mapping import unknown_national_status


def _fetch(conn, sql: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(sql)
        return [dict(row) for row in cur.fetchall()]


def fetch_municipalities(conn) -> list[dict]:
    return _fetch(
        conn,
        "SELECT safe_name, in_system, missing_decision_map FROM municipalities"
        " ORDER BY safe_name",
    )


def fetch_finished_proposal_decisions(conn) -> list[dict]:
    return _fetch(
        conn,
        "SELECT municipality_safe_name, raw_decision FROM proposals"
        " WHERE NOT voting_active AND raw_decision IS NOT NULL"
        " ORDER BY municipality_safe_name, matter_id",
    )


def fetch_decision_mappings(conn) -> list[dict]:
    return _fetch(
        conn,
        "SELECT municipality_safe_name, raw_decision, standardized_decision"
        " FROM decision_mappings ORDER BY municipality_safe_name, raw_decision",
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
    conn = connect(database_url())

    municipalities = fetch_municipalities(conn)
    finished_decisions = fetch_finished_proposal_decisions(conn)
    decision_mappings = fetch_decision_mappings(conn)

    computed = compute_missing_map(municipalities, finished_decisions, decision_mappings)

    newly_flagged: list[str] = []
    newly_cleared: list[str] = []
    for muni in municipalities:
        safe_name = muni["safe_name"]
        new_value = computed[safe_name]
        old_value = bool(muni.get("missing_decision_map"))
        if new_value == old_value:
            continue
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE municipalities SET missing_decision_map = %s WHERE safe_name = %s",
                (new_value, safe_name),
            )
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
