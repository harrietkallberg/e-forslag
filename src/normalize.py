from src.helpers import status_num, to_int, to_ts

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
