from src.helpers import status_num, to_int, to_ts, status_num_falun

def normalize_for_db(raw: dict, municipality_code: str) -> dict:
    """
    Convert record -> row for Supabase.
    For other municipalities later, we'll pass different municipality_code.
    """

    derived = status_num(
        raw.get("Status", ""),
        raw.get("Resultat", ""),
        raw.get("Beslut", ""),
    )

    return {
        # logical identity
        "municipality": municipality_code,                # e.g. "gbg"
        "matter_id": str(raw.get("MatterId")),            # municipality's own id

        # source-ish fields
        "matter_type_id": to_int(raw.get("MatterTypeId")),
        "created_at": to_ts(raw.get("CreatedAt")),
        "organization_unit_id": to_int(raw.get("OrganizationUnitId")),

        "concerns": raw.get("Gäller"),
        "title": raw.get("Rubrik"),
        "summary": raw.get("Sammanfattning"),
        "end_date": to_ts(raw.get("Slutdatum")),

        "status": raw.get("Status"),
        "send_to": raw.get("Lämnas_till"),
        "result": raw.get("Resultat"),
        "decision": raw.get("Beslut"),

        "votes": to_int(raw.get("Röster")),

        # derived flags for UI/AI
        "proposal_active": derived["proposal_active"],
        "voting_approved": derived["voting_approved"],
        "voting_active": derived["voting_active"],
        "progress_num": derived["progress_num"],
        "pending": derived["pending"],
        "flagged": derived["flagged"],
    }


def normalize_falun_for_db(raw: dict, municipality_code: str, status_mapping: dict) -> dict:
    """
    Convert Falun proposal record -> row for Supabase.
    Uses dynamic status mapping from analyze_falun_statuses().
    """
    
    # Get status (default to "röstning pågår" for active proposals)
    status_text = raw.get("status") or "röstning pågår"
    
    # Get decision/result text
    decision_text = raw.get("decision") or raw.get("Motivering från nämnd") or ""
    
    # Derive status flags using Falun-specific normalizer
    derived = status_num_falun(status_text, status_mapping)
    
    return {
        # logical identity
        "municipality": municipality_code,  # "falun"
        "matter_id": str(raw.get("proposal_id") or raw.get("MatterId") or ""),  # proposal ID from URL
        
        # source-ish fields
        "matter_type_id": to_int(raw.get("MatterTypeId")),
        "created_at": to_ts(raw.get("created_at") or raw.get("CreatedAt")),
        "organization_unit_id": to_int(raw.get("OrganizationUnitId")),
        
        "concerns": raw.get("concerns") or raw.get("Gäller"),
        "title": raw.get("title") or raw.get("Rubrik"),
        "summary": raw.get("summary") or raw.get("Sammanfattning"),
        "end_date": to_ts(raw.get("end_date") or raw.get("Slutdatum") or raw.get("Röstning avslutad")),
        
        "status": status_text,
        "send_to": raw.get("send_to") or raw.get("Lämnas_till"),
        "result": raw.get("result") or raw.get("Resultat"),
        "decision": decision_text,
        
        "votes": to_int(raw.get("votes") or raw.get("Röster") or raw.get("Antal röster")),
        
        # derived flags for UI/AI
        "proposal_active": derived["proposal_active"],
        "voting_approved": derived["voting_approved"],
        "voting_active": derived["voting_active"],
        "progress_num": derived["progress_num"],
        "pending": derived["pending"],
        "flagged": derived["flagged"],
    }
