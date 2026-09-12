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

It runs unattended on a schedule, so it lives next to sync_proposals.py and
embed_classify_proposals.py under src/jobs/ rather than in scripts/ — registered
as the `check-decision-mappings` console script in pyproject.toml, the same
pattern as `sync-proposals` and `embed-classify-proposals`. (The docstring used
to say `etl/jobs/`, and used to contrast this with the backup scripts as the
ones nobody schedules. Neither holds: the path is `src/jobs/`, and
`.github/workflows/backup-reference-data.yml` schedules the backups too.) Env
loading goes through etl.infra.db.load_env(), so all it needs in the
environment is DATABASE_URL, which lives in the gitignored .env.local.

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

# The whole mapping table, read the one way both this job and
# scripts/backup_decision_mappings.py want it. The two used to hold
# byte-identical copies of the same SELECT.
from etl.transform.decision_mapping import (
    fetch_decision_mappings,
    unknown_national_status,
    unknown_national_utfall,
)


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

    A reduction of `unmapped_labels` rather than a second pass over the same
    rows, so the two answers cannot disagree: a Kommun named in the FAILURE
    lines and left unflagged in `missing_decision_map` would be two answers to
    one question.

    (There was a `compute_missing_map` here that ran `unmapped_labels` and this
    back to back. `_check` needs both halves anyway and so called them
    separately, which left the wrapper with tests as its only caller — and a
    test asserting the wrapper agrees with its own second line asserts nothing.)
    """
    return {muni["safe_name"]: muni["safe_name"] in unmapped for muni in municipalities}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Flag Kommuner whose finished Förslag carry a raw_decision"
        " no decision_mappings row covers. Fails the run when there is one."
    )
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
        #
        # This check is older than the escalation, not scope added with it: it
        # was here as a WARNING and was already part of the exit condition under
        # the old `--fail-on-missing`. Escalating one of the two and leaving the
        # other behind would be the change. It is unreachable today — Phase 0
        # put a CHECK constraint on the column, so the row cannot land — which
        # makes it a tripwire on the schema's promise rather than on the data,
        # and `tests/jobs/test_check_decision_mappings.py` pins the constraint
        # itself so a later relaxation shows up as a red test.
        print(
            "FAILURE: decision_mappings uses Status names outside the national set: "
            + ", ".join(unknown_status)
        )
    unknown_utfall = sorted(unknown_national_utfall(decision_mappings))
    if unknown_utfall:
        # The same tripwire on ADR 0015's other closed set: an Utfall outside
        # the four has no chip colour, and only migration 0005's CHECK keeps
        # one from landing.
        print(
            "FAILURE: decision_mappings uses Utfall names outside the national set: "
            + ", ".join(unknown_utfall)
        )

    if not (unmapped or unknown_status or unknown_utfall):
        return
    if report_only:
        print("--report-only: exiting 0 despite the failures above.")
        return
    sys.exit(1)


if __name__ == "__main__":
    main()
