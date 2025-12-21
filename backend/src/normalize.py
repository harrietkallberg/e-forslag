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
    # Use progress_num and decision already calculated by fetch functions
    # (fetch functions handle active/archived and use municipality-specific categories)
    progress_num = raw.get("progress_num")
    decision = raw.get("decision") or raw.get("Resultat") or raw.get("resultat")
    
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
        "decision": raw.get("decision") or raw.get("Resultat") or raw.get("resultat"),
        "progress_num": progress_num,
        "voting_active": raw.get("voting_active", 0),
    }