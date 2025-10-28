import os
import requests
from datetime import datetime
import json

API_URL = "https://eforslag.goteborg.se/api/matterstatistic"

GOTEBORG_API_KEY = os.environ["GOTEBORG_API_KEY"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]



def status_num(status_text: str, result_text: str, decision_text: str) -> dict:
    """
    Derive structured status flags for a Göteborgsförslag.
    Returns dict:
        proposal_active: bool - still considered 'active' in feed
        voting_approved: bool - passed baseline rules
        voting_active: bool   - currently collecting signatures
        progress_num: int     - stage in process (0..4)
        pending: bool         - waiting on nämnd decision
        flag: bool            - political decision went against voters' will
    """

    s = (status_text or "").lower()
    r = (result_text or "").lower()
    d = (decision_text or "").lower()

    status = {
        "proposal_active": True,
        "voting_approved": True,
        "voting_active": True,
        "progress_num": 0,
        "pending": False,
        "flag": False,
    }

    # archived / closed marker: proposal shouldn't appear as "live"
    if "godkänd arkiverad" in s:
        status["proposal_active"] = False

    # disqualified early (rule violation)
    if "uppfyller ej regelverket" in r:
        status.update({
            "voting_approved": False,
            "voting_active": False,
            "progress_num": 1,
        })

    # collecting signatures
    elif "samlar underskrifter" in s:
        status["progress_num"] = 2

    # waiting on political decision after signatures
    elif "inväntar beslut från nämnd" in s and not r and not d:
        status.update({
            "progress_num": 3,
            "pending": True,
        })

    # signature campaign ended (not enough signatures), but no decision text
    elif ("för få underskrifter" in r or "få underskrifter" in r) and not d:
        status["progress_num"] = 3

    # final decision exists
    elif d:
        if "genomförs inte" in r or "genomf\u00f6rs inte" in r:
            status.update({
                "flag": True,
                "progress_num": 4,
            })
        elif "genomförs" in r or "genomf\u00f6rs" in r:
            status["progress_num"] = 4

    return status


def to_ts(val):
    if not val:
        return None
    try:
        return datetime.fromisoformat(val).isoformat() + "Z"
    except Exception:
        return None


def to_int(val):
    if val is None:
        return None
    try:
        return int(str(val).strip())
    except ValueError:
        return None


def normalize_for_db(raw: dict, municipality_code: str) -> dict:
    """
    Convert Göteborg record -> row for Supabase.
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
        "flag": derived["flag"],
    }


def upsert_supabase(rows: list[dict]):
    """
    Upsert based on (municipality, matter_id) as our unique identity.
    Requires:
      unique (municipality, matter_id)
    in the DB schema.
    """

    now_iso = datetime.utcnow().isoformat() + "Z"
    payload = []
    for r in rows:
        row = dict(r)
        row["updated_at"] = now_iso
        payload.append(row)

    resp = requests.post(
        f"{SUPABASE_URL}/rest/v1/proposals?on_conflict=municipality,matter_id",
        headers={
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates"
        },
        json=payload,
        timeout=30,
    )

    if resp.status_code >= 300:
        print("Supabase upsert failed:", resp.status_code, resp.text)
        resp.raise_for_status()

    print("Supabase upsert OK:", resp.status_code)


def main():
    os.makedirs("data", exist_ok=True)
    municipality_code = 'gbg'

    # 1. fetch Göteborg data
    r = requests.get(
        API_URL,
        headers={"x-apikey": GOTEBORG_API_KEY},
        timeout=10
    )
    r.raise_for_status()
    payload = r.json()

    # API structure might be `{ "Matter": [ ... ] }` or a list
    if isinstance(payload, dict) and "Matter" in payload:
        items = payload["Matter"]
    else:
        items = payload

    print(f"Fetched {len(items)} proposals from Göteborg")

    rows = [normalize_for_db(item, municipality_code=municipality_code) for item in items]

    # 3. write local debug/export JSONs for frontend
    active_rows = [row for row in rows if row["proposal_active"]]
    archived_rows = [row for row in rows if not row["proposal_active"]]

    with open("data/goteborg_active.json", "w", encoding="utf-8") as f:
        json.dump(active_rows, f, ensure_ascii=False, indent=2)

    with open("data/goteborg_archived.json", "w", encoding="utf-8") as f:
        json.dump(archived_rows, f, ensure_ascii=False, indent=2)

    with open("data/merged.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    # 4. upsert into Supabase (dedupe by municipality + matter_id)
    upsert_supabase(rows)


if __name__ == "__main__":
    main()
