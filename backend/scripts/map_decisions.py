"""
Interactive fixer for municipalities flagged by check-decision-mappings.

**Pending retirement, and still on Supabase on purpose.** Retiring this script
is blocked on a human mapping pass, so Phase 4 left it working rather than
half-migrating a file that is about to be deleted. It is therefore the last
caller of `etl.infra.supabase_client`, which survives for it alone (see that
module's docstring), and the last thing keeping `supabase` in requirements.txt.
It still reads and writes `decision_mappings.progress_num`, a column ADR 0009
dropped from the Neon schema — that is not a bug here, because Supabase is what
this targets and Supabase still has the column. It becomes one the moment
anyone repoints this at Neon, which is why the repoint and the retirement are
the same piece of work — do one without the other and this writes a column that
no longer exists.

For each in_system municipality with missing_decision_map = true (or the
municipalities passed on the command line), this walks through every
raw_decision on its finished proposals that has no row yet in
decision_mappings, shows the standardized_decision options already in use
elsewhere (so wording/progress_num stay consistent), and inserts your
answer.

Once a municipality's raw decisions are all mapped, this immediately clears
its missing_decision_map flag rather than waiting for the next scheduled
run of check-decision-mappings.

Assumed schema: Supabase's, which is check-decision-mappings' plus
decision_mappings.progress_num.

Usage (from backend/):
    python scripts/map_decisions.py                 # all flagged municipalities
    python scripts/map_decisions.py gotland-980     # just this one
    python scripts/map_decisions.py --dry-run       # preview only, no writes
"""

from __future__ import annotations

import argparse
import os
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

from etl.infra.supabase_client import create_service_client

BACKEND_DIR = Path(__file__).resolve().parent.parent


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


def fetch_target_municipalities(supabase, only: list[str] | None) -> list[str]:
    if only:
        return only
    resp = (
        supabase.table("municipalities")
        .select("safe_name")
        .eq("in_system", True)
        .eq("missing_decision_map", True)
        .execute()
    )
    return [row["safe_name"] for row in (resp.data or [])]


def fetch_missing_raw_decisions(supabase, safe_name: str) -> list[tuple[str, int]]:
    finished = (
        supabase.table("proposals")
        .select("raw_decision")
        .eq("municipality_safe_name", safe_name)
        .eq("voting_active", False)
        .not_.is_("raw_decision", "null")
        .execute()
    ).data or []

    mapped_resp = (
        supabase.table("decision_mappings")
        .select("raw_decision")
        .eq("municipality_safe_name", safe_name)
        .execute()
    )
    mapped = {row["raw_decision"] for row in (mapped_resp.data or [])}

    counts = Counter(row["raw_decision"] for row in finished)
    missing = [(raw, n) for raw, n in counts.items() if raw not in mapped]
    return sorted(missing, key=lambda pair: -pair[1])


def fetch_standardized_options(supabase) -> list[tuple[str, int]]:
    resp = (
        supabase.table("decision_mappings")
        .select("standardized_decision, progress_num")
        .execute()
    )
    seen: dict[str, int] = {}
    for row in resp.data or []:
        seen.setdefault(row["standardized_decision"], row["progress_num"])
    return sorted(seen.items())


def prompt_for_mapping(
    raw_decision: str, occurrences: int, options: list[tuple[str, int]]
) -> tuple[str, int] | None | str:
    """Returns (standardized_decision, progress_num), None to skip, or 'quit'."""
    print(f"\n  Raw decision: {raw_decision!r}  ({occurrences} occurrence(s))")
    for i, (name, progress_num) in enumerate(options, start=1):
        print(f"    {i}. {name}  (progress_num={progress_num})")
    print("    n. Enter a new standardized_decision")
    print("    s. Skip for now")
    print("    q. Quit")

    choice = input("  > ").strip().lower()
    if choice == "q":
        return "quit"
    if choice in ("s", ""):
        return None
    if choice == "n":
        name = input("    New standardized_decision: ").strip()
        while True:
            raw_num = input("    progress_num (integer): ").strip()
            try:
                return name, int(raw_num)
            except ValueError:
                print("    Please enter an integer.")
    try:
        idx = int(choice)
        if 1 <= idx <= len(options):
            return options[idx - 1]
    except ValueError:
        pass
    print("  Not a valid choice, try again.")
    return prompt_for_mapping(raw_decision, occurrences, options)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "municipalities",
        nargs="*",
        help="Specific municipality safe_names to fix. Defaults to all flagged municipalities.",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview without writing to Supabase."
    )
    args = parser.parse_args()

    _load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )

    targets = fetch_target_municipalities(supabase, args.municipalities or None)
    if not targets:
        print("Nothing to fix — no flagged municipalities.")
        return

    options = fetch_standardized_options(supabase)

    for safe_name in targets:
        missing = fetch_missing_raw_decisions(supabase, safe_name)
        if not missing:
            print(f"\n{safe_name}: nothing missing (flag will be cleared).")
            if not args.dry_run:
                supabase.table("municipalities").update(
                    {"missing_decision_map": False}
                ).eq("safe_name", safe_name).execute()
            continue

        print(f"\n=== {safe_name} — {len(missing)} unmapped raw decision(s) ===")
        quit_all = False
        all_resolved = True

        for raw_decision, occurrences in missing:
            result = prompt_for_mapping(raw_decision, occurrences, options)
            if result == "quit":
                quit_all = True
                all_resolved = False
                break
            if result is None:
                all_resolved = False
                continue

            standardized_decision, progress_num = result
            if not args.dry_run:
                supabase.table("decision_mappings").insert(
                    {
                        "municipality_safe_name": safe_name,
                        "raw_decision": raw_decision,
                        "standardized_decision": standardized_decision,
                        "progress_num": progress_num,
                    }
                ).execute()
            print(f"    -> saved as {standardized_decision!r} (progress_num={progress_num})")

            if not any(name == standardized_decision for name, _ in options):
                options.append((standardized_decision, progress_num))
                options.sort()

        if all_resolved and not args.dry_run:
            supabase.table("municipalities").update(
                {"missing_decision_map": False}
            ).eq("safe_name", safe_name).execute()
            print(f"{safe_name}: all mapped, flag cleared.")
        elif all_resolved and args.dry_run:
            print(f"{safe_name}: all mapped (dry run — flag not cleared).")
        else:
            print(f"WARNING: {safe_name}: still has unmapped raw decisions, flag left as-is.")

        if quit_all:
            print("\nQuit requested — stopping.")
            break


if __name__ == "__main__":
    main()