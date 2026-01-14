from src.helpers import to_int, to_ts

def normalize_for_db(raw: dict, municipality_code: str) -> dict:
    """
    Unified normalization function for both URL-based and Göteborg proposals.
    Handles field name differences between sources and maps to consistent DB structure.
    
    Args:
        raw: Proposal dict from either URL-based fetch or Göteborg API
        municipality_code: Municipality identifier (e.g., 'goteborg', 'falun', 'boden')
    
    Returns:
        Dict with standardized fields for Supabase upsert
    """
    # Use progress/decision already calculated by fetch functions
    # (fetch functions handle active/archived and use municipality-specific categories)
    progress_num = raw.get("progress_num")

    # Raw/original decision text (municipality-specific label)
    raw_decision = (
        raw.get("raw_decision")
        or raw.get("decision")
        or raw.get("Resultat")
        or raw.get("resultat")
    )

    # Standardized decision label (controlled vocabulary)
    standardized_decision = raw.get("standardized_decision")

    # Voting active flag:
    # - Prefer explicit value from fetch layer
    # - Fallback: treat progress_num == 2 as active (collecting signatures/votes)
    # - Always convert to boolean (True/False) before upserting to Supabase
    voting_active = raw.get("voting_active")
    if voting_active is None:
        voting_active = True if progress_num == 2 else False
    else:
        # Ensure voting_active is always a boolean (convert 1/0 to True/False if needed)
        voting_active = bool(voting_active)
    
    return {
        # logical identity
        "municipality": municipality_code,
        "matter_id": str(raw.get("proposal_id") or raw.get("MatterId") or ""),
        
        # Content fields (handle both naming conventions)
        "concerns": raw.get("concerns") or raw.get("Gäller"), # None for URL-based, populated for GBG
        "title": raw.get("title") or raw.get("Rubrik"),
        "description": raw.get("description"),  # None for GBG, populated for URL-based
        "summary": raw.get("summary") or raw.get("Sammanfattning"), # None for URL-based, populated for GBG
        "end_date": to_ts(
            raw.get("end_date") or 
            raw.get("Slutdatum") or 
            raw.get("Röstning avslutad")
        ),
        
        "send_to": raw.get("send_to") or raw.get("Lämnas_till"),
        "votes": to_int(
            raw.get("votes") or 
            raw.get("Röster") or 
            raw.get("Antal röster")
        ),
        
        # Derived fields
        "raw_decision": raw_decision,
        "standardized_decision": standardized_decision,
        "progress_num": progress_num,
        "voting_active": voting_active,
    }