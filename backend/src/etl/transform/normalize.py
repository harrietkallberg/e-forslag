from src.rostlank import attach_rostlank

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

def normalize_for_db(raw: dict, municipality_safe_name: str, base_url: str = None) -> dict:
    """
    Unified normalization mapping raw keys to Supabase columns.
    Attaches Röstlänk for the standard show-URL pattern when base_url is known.
    """
    matter_id = str(raw.get("proposal_id") or raw.get("MatterId") or "")
    return {
        "municipality_safe_name": municipality_safe_name,
        "matter_id": matter_id,
        "title": raw.get("title") or raw.get("Rubrik"),
        "description": raw.get("description"), # URL-based
        "summary": raw.get("summary") or raw.get("Sammanfattning"), # GBG-based
        "concerns": raw.get("concerns") or raw.get("Gäller"), # GBG-based
        "send_to": raw.get("send_to") or raw.get("Lämnas_till"), # GBG-based
        "end_date": to_ts(raw.get("end_date") or raw.get("Slutdatum") or raw.get("Röstning avslutad")),
        "votes": to_int(raw.get("votes") or raw.get("Röster") or raw.get("Antal röster")),
        "raw_decision": raw.get("raw_decision"),
        "standardized_decision": raw.get("standardized_decision"),
        "voting_active": bool(raw.get("voting_active")),
        "progress_num": raw.get("progress_num"),
        "rostlank": attach_rostlank({"matter_id": matter_id, "base_url": base_url}),
    }
