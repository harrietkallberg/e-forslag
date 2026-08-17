from typing import Any, Dict, Mapping, Optional

ACTIVE_STANDARDIZED_DECISION = "Röstning pågår"
ACTIVE_PROGRESS_NUM = 2
ORPHAN_RAW_DECISION = "Ej längre listad"

NATIONAL_STATUS = frozenset(
    {
        "Avvisat utan publicering",
        "Utreds ej, för få röster",
        "Ej längre listad",
        "Genomförs ej",
        "Utredning pågår",
        "Beslut fattat",
        "Röstning pågår",
        "Genomförs",
    }
)


def unknown_national_status(decision_mappings: list) -> set:
    """Return standardized_decision values that are not in the closed national set."""
    unknown = set()
    for row in decision_mappings:
        name = row.get("standardized_decision")
        if name and name not in NATIONAL_STATUS:
            unknown.add(name)
    return unknown


def fetch_municipality_context(supabase, safe_name):
    """Fetches Ground Truth (Threshold + Decision Mappings) from Supabase."""
    mun_res = supabase.table("municipalities").select("voting_threshold").eq("safe_name", safe_name).single().execute()
    map_res = supabase.table("decision_mappings").select("raw_decision, standardized_decision, progress_num").eq("municipality_safe_name", safe_name).execute()
    return {
        "threshold": mun_res.data.get("voting_threshold", 0) if mun_res.data else 0,
        "mappings": {row['raw_decision']: row for row in map_res.data}
    }


def apply_standardized_decision(proposal, context):
    """Applies DB-driven logic to a single proposal."""
    # Still-open proposals never have a raw_decision to look up — they always
    # mean the same thing, so stamp them directly instead of falling through
    # to "uncategorized".
    if proposal.get("voting_active"):
        proposal["standardized_decision"] = ACTIVE_STANDARDIZED_DECISION
        proposal["progress_num"] = ACTIVE_PROGRESS_NUM
        return proposal

    # Handle the various ways the raw decision text might be keyed
    raw_label = (proposal.get("raw_decision") or proposal.get("decision_raw") or "").strip()
    mapping = context["mappings"].get(raw_label)
    existing_progress = proposal.get("progress_num")

    if mapping:
        proposal["standardized_decision"] = mapping["standardized_decision"]
        if mapping["standardized_decision"] == "Avvisat utan publicering":
            proposal["progress_num"] = None
        elif mapping["standardized_decision"] == ORPHAN_RAW_DECISION:
            proposal["progress_num"] = existing_progress
        else:
            proposal["progress_num"] = mapping["progress_num"]
    else:
        # No decision_mappings row for this raw_decision — whether raw_decision
        # is empty/not yet scraped, or it's real text nobody has mapped yet.
        # standardized_decision must only ever hold a value from the
        # standardized list, or null — never a synthetic "uncategorized"
        # string. check_decision_mappings.py already flags municipalities
        # with an unmapped (non-null) raw_decision so a real mapping gets
        # added instead.
        proposal["standardized_decision"] = None
        proposal["progress_num"] = existing_progress

    return proposal


def orphan_fallback_from_context(context: Mapping[str, Any]) -> Dict[str, Any]:
    """Resolve orphan status fields via decision_mappings, like any raw label."""
    resolved = apply_standardized_decision(
        {"voting_active": False, "raw_decision": ORPHAN_RAW_DECISION},
        context,
    )
    return {
        "standardized_decision": resolved["standardized_decision"],
        "progress_num": resolved["progress_num"],
    }


def has_leftover_status(row: Mapping[str, Any]) -> bool:
    """True when leftover Status is already Avslutat (not empty or Röstning pågår)."""
    leftover = row.get("standardized_decision")
    return leftover not in (None, "", "Röstning pågår")


def orphan_patch_for_row(
    existing_row: Mapping[str, Any],
    orphan_fallback: Mapping[str, Any],
) -> Dict[str, Any]:
    """Patch fields for a true orphan; never write progress_num (ADR 0002)."""
    patch: Dict[str, Any] = {}
    if not existing_row.get("raw_decision"):
        patch["raw_decision"] = ORPHAN_RAW_DECISION
    if not has_leftover_status(existing_row):
        patch["standardized_decision"] = ORPHAN_RAW_DECISION
    return patch
