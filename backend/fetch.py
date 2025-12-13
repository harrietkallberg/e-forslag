import os
import requests
from datetime import datetime
import json
from pathlib import Path
from dotenv import load_dotenv
from src.normalize import normalize_for_db
from src.gbg_fetch import fetch_goteborg

# Load .env.local if it exists (for local development)
# This won't override existing environment variables (e.g., from GitHub Actions)
backend_dir = Path(__file__).parent
env_local_path = backend_dir / ".env.local"
env_path = backend_dir / ".env"

if env_local_path.exists():
    load_dotenv(env_local_path)
    print(f"Loaded environment variables from {env_local_path}")
elif env_path.exists():
    load_dotenv(env_path)
    print(f"Loaded environment variables from {env_path}")
else:
    print(f"Warning: No .env.local or .env file found in {backend_dir}")
    print("Environment variables must be set manually or via system environment")

# Check for required environment variables
required_vars = ["GOTEBORG_API_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"]
missing_vars = [var for var in required_vars if var not in os.environ]

if missing_vars:
    raise ValueError(
        f"Missing required environment variables: {', '.join(missing_vars)}\n"
        f"Please create a .env.local file in {backend_dir} with these variables."
    )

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

    # 4. upsert into Supabase (dedupe by municipality + matter_id)
    upsert_supabase(rows)

if __name__ == "__main__":
    main()
