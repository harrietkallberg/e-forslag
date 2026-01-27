from datetime import datetime
from typing import Optional, Dict, Any

def to_ts(val):
    if not val: return None
    try:
        return datetime.fromisoformat(val).isoformat() + "Z"
    except Exception:
        return None

def to_int(val):
    if val is None: return None
    try:
        return int(str(val).strip())
    except ValueError:
        return None

def fetch_municipality_context(supabase, safe_name):
    """Fetches Ground Truth (Threshold + Decision Mappings) from Supabase."""
    mun_res = supabase.table("municipalities").select("voting_threshold").eq("safe_name", safe_name).single().execute()
    map_res = supabase.table("decision_mappings").select("raw_label, category, progress_num").eq("municipality_safe_name", safe_name).execute()
    return {
        "threshold": mun_res.data.get("voting_threshold", 0) if mun_res.data else 0,
        "mappings": {row['raw_label']: row for row in map_res.data}
    }

def apply_standardized_decision(proposal, context):
    """Applies DB-driven logic to a single proposal."""
    # Handle the various ways the raw decision text might be keyed
    raw_label = (proposal.get("raw_decision") or proposal.get("decision_raw") or "").strip()
    mapping = context["mappings"].get(raw_label)

    if mapping:
        proposal["standardized_decision"] = mapping["category"]
        proposal["progress_num"] = mapping["progress_num"]
    else:
        # Default for unknown labels or active proposals (already set to 2)
        if proposal.get("progress_num") != 2:
            proposal["standardized_decision"] = "uncategorized"
            proposal["progress_num"] = 1 
            
    return proposal