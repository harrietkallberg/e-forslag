from datetime import datetime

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

def attach_rostlank(parts: dict):
    """
    Standard provider: `{base_url}/show/{matter_id}` (trailing slash on base stripped).
    Returns None when either part is missing — never invent a host.
    """
    matter_id = str(parts.get("matter_id") or "").strip()
    base_url = str(parts.get("base_url") or "").strip()
    if not matter_id or not base_url:
        return None
    return f"{base_url.rstrip('/')}/show/{matter_id}"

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
        # Expected shape by this point: mirror_proposal_files (infra/storage_client.py)
        # has already replaced the raw {name, url} pairs from url_fetch.py with
        # {name, source_url, storage_path, storage_url} — normalize just passes
        # whatever it's given through untouched.
        "files": raw.get("files") or [],
    }