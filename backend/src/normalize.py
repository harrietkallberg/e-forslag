from src.helpers import gbg_progress_num, to_int, to_ts

def normalize_gbg_for_db(raw: dict, municipality_code: str) -> dict:
    """
    Convert Göteborg proposal record -> row for Supabase.
    """
    progress_num = gbg_progress_num(
        raw.get("Status", ""),
        raw.get("Resultat", ""),
        raw.get("Beslut", ""),
    )

    return {
        # logical identity
        "municipality": municipality_code,  # e.g. "gbg"
        "matter_id": str(raw.get("MatterId")),  # municipality's own id

        "concerns": raw.get("Gäller"),
        "title": raw.get("Rubrik"),
        "description": None,  # GBG API doesn't provide description field
        "summary": raw.get("Sammanfattning"),
        "end_date": to_ts(raw.get("Slutdatum")),

        "status": raw.get("Status"),
        "send_to": raw.get("Lämnas_till"),

        "votes": to_int(raw.get("Röster")),

        # derived fields
        "decision": raw.get("Resultat"),
        "progress_num": progress_num,
        "voting_active": raw.get("voting_active", 0),
    }


def normalize_municipality_for_db(raw: dict, municipality_code: str) -> dict:
    """
    Convert URL fetched municipality proposal record -> row for Supabase.
    Note: progress_num is already calculated in fetch_municipality().
    """
    return {
        # logical identity
        "municipality": municipality_code,
        "matter_id": str(raw.get("proposal_id") or raw.get("MatterId") or ""),  # proposal ID from URL
        
        "concerns": raw.get("concerns") or raw.get("Gäller"),
        "title": raw.get("title") or raw.get("Rubrik"),
        "description": raw.get("description"),
        "summary": raw.get("summary") or raw.get("Sammanfattning"),
        "end_date": to_ts(raw.get("end_date") or raw.get("Slutdatum") or raw.get("Röstning avslutad")),
        
        "status": raw.get("status"),
        "send_to": raw.get("send_to") or raw.get("Lämnas_till"),
        "votes": to_int(raw.get("votes") or raw.get("Röster") or raw.get("Antal röster")),
        
        # derived fields (already calculated in fetch_municipality)
        "decision": raw.get("decision"),
        "progress_num": raw.get("progress_num"),
        "voting_active": raw.get("voting_active", 0),
    }
