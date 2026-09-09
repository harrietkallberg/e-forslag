"""
Periodic integrity check: for each in_system municipality, verify that every
raw_decision on its finished proposals (voting_active = false, raw_decision
IS NOT NULL) has a matching row in decision_mappings. Writes the result back
onto municipalities.missing_decision_map:

  - True  -> municipality is in_system AND has at least one raw_decision on
             a finished proposal with no row in decision_mappings.
  - False -> everything else (in_system with full coverage, or not
             in_system at all).

**An unmapped label fails the run.** Under ADR 0009 Status is a join onto
decision_mappings, and an unmapped raw_decision resolves to no Status at all,
which omits the Förslag from every visitor surface. The gap used to be
cosmetic — this job printed a warning unless someone passed --fail-on-missing,
which the scheduled workflow never did — and is now an outage for exactly the
rows carrying that label. So failing is the default, and the output names the
label, the Kommun and how many Förslag it hides, because that is what someone
woken by a red run needs. `--report-only` reads the state without the non-zero
exit; the schedule must not pass it.

This job only marks the problem — it does not fix it. Run
scripts/map_decisions.py (separate, interactive, run-locally script)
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
    check-decision-mappings [--report-only]              # after `pip install -e .`
    python src/jobs/check_decision_mappings.py [--report-only]  # direct invocation
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict

from etl.infra.db import connect, database_url, fetch, load_env
from etl.transform.decision_mapping import unknown_national_status


def fetch_municipalities(conn) -> list[dict]:
    return fetch(
        conn,
        "SELECT safe_name, in_system, missing_decision_map FROM municipalities"
        " ORDER BY safe_name",
    )


def fetch_finished_proposal_decisions(conn) -> list[dict]:
    """Finished Förslag whose visibility actually depends on the mapping join.

    A delisted Förslag's does not. `proposals_public` resolves
    `proposal_enrichment.delisted_at` before it reaches the mapping (ADR 0008,
    and ADR 0011 again: "Delisting still wins"), so such a Förslag is off every
    visitor surface whatever its raw label maps to, and mapping the label would
    not bring it back. Including it was harmless while an unmapped label only
    printed a warning; now that it fails the run, it would fail every night over
    a Kommun with nothing wrong with it. On the migrated corpus that is
    falun-2080, whose 22 delisted Förslag carry the ADR 0002-era orphan stamp
    `raw_decision = 'Ej längre listad'`.
    """
    return fetch(
        conn,
        "SELECT p.municipality_safe_name, p.raw_decision FROM proposals p"
        " LEFT JOIN proposal_enrichment e"
        "   ON e.municipality_safe_name = p.municipality_safe_name"
        "  AND e.matter_id = p.matter_id"
        " WHERE NOT p.voting_active AND p.raw_decision IS NOT NULL"
        "   AND e.delisted_at IS NULL"
        " ORDER BY p.municipality_safe_name, p.matter_id",
    )


def fetch_decision_mappings(conn) -> list[dict]:
    return fetch(
        conn,
        "SELECT municipality_safe_name, raw_decision, standardized_decision"
        " FROM decision_mappings ORDER BY municipality_safe_name, raw_decision",
    )


def unmapped_labels(
    municipalities: list[dict],
    finished_decisions: list[dict],
    decision_mappings: list[dict],
) -> dict[str, dict[str, int]]:
    """Per in_system Kommun, each unmapped label and how many Förslag it hides.

    `compute_missing_map` reduces this to the yes/no that
    `municipalities.missing_decision_map` stores. The counts exist because a
    failing run has to be actionable: which label, whose, and how much of the
    catalogue stopped reaching visitors while it stays unmapped (ADR 0009).
    """
    in_system = {
        muni["safe_name"] for muni in municipalities if muni.get("in_system")
    }

    mapped_raw_by_muni: dict[str, set[str]] = defaultdict(set)
    for row in decision_mappings:
        mapped_raw_by_muni[row["municipality_safe_name"]].add(row["raw_decision"])

    unmapped: dict[str, dict[str, int]] = {}
    for row in finished_decisions:
        safe_name = row["municipality_safe_name"]
        if safe_name not in in_system:
            continue
        raw_decision = row["raw_decision"]
        if raw_decision in mapped_raw_by_muni.get(safe_name, set()):
            continue
        counts = unmapped.setdefault(safe_name, {})
        counts[raw_decision] = counts.get(raw_decision, 0) + 1
    return unmapped


def missing_map_from_unmapped(
    municipalities: list[dict],
    unmapped: dict[str, dict[str, int]],
) -> dict[str, bool]:
    """Reduce the per-label report to the yes/no the column stores.

    Split out from `compute_missing_map` because `_check` needs both halves and
    the reduction must not be able to disagree with the report it is printed
    beside: a Kommun named in the FAILURE lines and left unflagged in
    `missing_decision_map` would be two answers to one question.
    """
    return {muni["safe_name"]: muni["safe_name"] in unmapped for muni in municipalities}


def compute_missing_map(
    municipalities: list[dict],
    finished_decisions: list[dict],
    decision_mappings: list[dict],
) -> dict[str, bool]:
    unmapped = unmapped_labels(municipalities, finished_decisions, decision_mappings)
    return missing_map_from_unmapped(municipalities, unmapped)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-only",
        action="store_true",
        help=(
            "Record the flags and print the report, but exit 0 even when a label"
            " is unmapped. For reading the state by hand — the scheduled run must"
            " not pass it, because an unmapped label hides Förslag (ADR 0009)."
        ),
    )
    args = parser.parse_args()

    load_env()
    with connect(database_url()) as conn:
        _check(conn, report_only=args.report_only)


def _check(conn, *, report_only: bool = False) -> None:
    municipalities = fetch_municipalities(conn)
    finished_decisions = fetch_finished_proposal_decisions(conn)
    decision_mappings = fetch_decision_mappings(conn)

    unmapped = unmapped_labels(municipalities, finished_decisions, decision_mappings)
    computed = missing_map_from_unmapped(municipalities, unmapped)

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
    hidden = sum(sum(counts.values()) for counts in unmapped.values())

    print(f"Checked {len(municipalities)} municipalities.")
    print(f"Currently flagged (missing_decision_map = true): {len(still_flagged)}")
    if newly_flagged:
        print(f"Newly flagged this run: {', '.join(sorted(newly_flagged))}")
    if newly_cleared:
        print(f"Newly cleared this run: {', '.join(sorted(newly_cleared))}")

    if unmapped:
        # Not a warning. Under ADR 0009 these Förslag resolve to no Status and
        # `proposals_public` does not return them, so this is the count of
        # Förslag currently invisible to visitors.
        print(
            f"FAILURE: {hidden} Förslag are hidden from visitors because their"
            f" raw_decision is unmapped, across {len(unmapped)} municipalities:"
        )
        for safe_name in sorted(unmapped):
            for label, count in sorted(unmapped[safe_name].items()):
                print(f"  {safe_name}: {label!r} hides {count} Förslag")
    if unknown_status:
        # Same failure, one step earlier: a Status outside the closed national
        # set (ADR 0005) is not a value any visitor surface knows how to show.
        print(
            "FAILURE: decision_mappings uses Status names outside the national set: "
            + ", ".join(unknown_status)
        )

    if not (unmapped or unknown_status):
        return
    if report_only:
        print("--report-only: exiting 0 despite the failures above.")
        return
    sys.exit(1)


if __name__ == "__main__":
    main()
