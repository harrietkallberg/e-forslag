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

`progress_num` is gone from the schema (ADR 0009) and so from this file. Each
raw label maps to `{standardized_decision, utfall}`: since ADR 0015 one row
holds a Status *and* an optional Utfall, and a copy holding only the Status
could not restore what the Kommun decided. Since migration 0007 the row can
also carry a "behöver nytt värde" note — an operator saying the label fits no
national value — and the value carries it as `needs_new_value_note`, so a
restore puts the flag back with the row it is about. `utfall` and the note are
written even when null, so every value has the same shape and a diff shows only
real changes. The old
`uncategorized_raw_decisions` section is gone too: `standardized_decision` is
NOT NULL with a CHECK against the closed national set (ADR 0005), so an
uncategorized row can no longer be stored, let alone reported.

Usage (from backend/):
    python scripts/backup_decision_mappings.py
"""

from __future__ import annotations

from pathlib import Path

# The same read `jobs.check_decision_mappings` runs. It used to be a
# byte-identical copy here — same SQL, same ORDER BY, same name — which is one
# SELECT with two places to fix.
from etl.transform.decision_mapping import fetch_decision_mappings
from jobs.reference_backup import run_backup

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BACKEND_DIR / "backups" / "decision_mappings.json"


def build_backup(rows: list[dict]) -> dict:
    """Kommun -> raw label -> the row's whole meaning, named as its columns.

    Each value carries `standardized_decision`, `utfall` (ADR 0015) and
    `needs_new_value_note` (migration 0007), the last two included even when
    null, so a restore is lossless and a row's shape never depends on its data.
    The keys are the column names, so a restore writes them back without
    translating.
    """
    mappings: dict[str, dict[str, dict[str, str | None]]] = {}
    for row in rows:
        safe_name = row["municipality_safe_name"]
        mappings.setdefault(safe_name, {})[row["raw_decision"]] = {
            "standardized_decision": row["standardized_decision"],
            "utfall": row.get("utfall"),
            "needs_new_value_note": row.get("needs_new_value_note"),
        }
    return {"municipality_decision_mappings": mappings}


def describe(backup: dict) -> str:
    mappings = backup["municipality_decision_mappings"]
    return (
        f"Wrote {sum(len(v) for v in mappings.values())} raw-decision mappings"
        f" across {len(mappings)} municipalities to {OUTPUT_PATH}"
    )


def main() -> None:
    run_backup(
        fetch_rows=fetch_decision_mappings,
        build_backup=build_backup,
        output_path=OUTPUT_PATH,
        # An empty read is far likelier to be a broken connection than a
        # deliberately emptied table, and replacing the only off-platform copy
        # of 191 human judgements with `{}` is the exact loss this script exists
        # to prevent.
        empty_read_message=(
            "Refusing to overwrite the backup: decision_mappings came back empty."
        ),
        describe=describe,
    )


if __name__ == "__main__":
    main()
