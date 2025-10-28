import os
import requests
from datetime import datetime
import json
from src.normalize import normalize_for_db
from src.gbg_fetch import fetch_goteborg


GOTEBORG_API_KEY = os.environ["GOTEBORG_API_KEY"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]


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

    items = fetch_goteborg(GOTEBORG_API_KEY)

    print(f"Fetched {len(items)} proposals from Göteborg")

    rows = [normalize_for_db(item, municipality_code=municipality_code) for item in items]

    # 3. write local debug/export JSONs for frontend
    active_rows = [row for row in rows if row["proposal_active"]]
    archived_rows = [row for row in rows if not row["proposal_active"]]

    with open(f"data/{municipality_code}_active.json", "w", encoding="utf-8") as f:
        json.dump(active_rows, f, ensure_ascii=False, indent=2)

    with open(f"data/{municipality_code}_archived.json", "w", encoding="utf-8") as f:
        json.dump(archived_rows, f, ensure_ascii=False, indent=2)

    with open(f"data/{municipality_code}_merged.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    # 4. upsert into Supabase (dedupe by municipality + matter_id)
    upsert_supabase(rows)


if __name__ == "__main__":
    main()
