import os
import requests
from datetime import datetime
import json
from pathlib import Path
from dotenv import load_dotenv
from tqdm import tqdm
from src.normalize import normalize_for_db
from src.gbg_fetch import fetch_goteborg_unified
from src.url_fetch import fetch_municipality, list_municipalities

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
    total_upserted = 0
    
    # Fetch Göteborg proposals
    #print("Fetching Göteborg proposals...")
    #municipality_code_gbg = 'goteborg'
    #try:
    #    gbg_items = fetch_goteborg_unified(GOTEBORG_API_KEY)
    #    print(f"Fetched {len(gbg_items)} proposals from Göteborg")
        
    #    print(f"Normalizing Göteborg proposals...")
    #    gbg_rows = [normalize_for_db(item, municipality_code=municipality_code_gbg) for item in gbg_items]
    #    print(f"Normalized {len(gbg_rows)} Göteborg proposals")
        
        # Upsert Göteborg proposals immediately
    #    if gbg_rows:
    #        print(f"Upserting {len(gbg_rows)} Göteborg proposals to Supabase...")
    #        upsert_supabase(gbg_rows)
    #        total_upserted += len(gbg_rows)
    #        print(f"✓ Successfully saved {len(gbg_rows)} Göteborg proposals")
    #except Exception as e:
    #    print(f"Error fetching Göteborg proposals: {e}")
    #    import traceback
    #    traceback.print_exc()
    #    # Continue with other municipalities if Göteborg fails
    
    # Fetch URL-based municipality proposals (e.g., Falun, Boden, Piteå, etc.)
    url_municipalities = ['sorsele']
    total_municipalities = len(url_municipalities)
    print(f"\nFound {total_municipalities} URL-based municipalities")
    
    # Progress bar for municipalities
    with tqdm(total=total_municipalities, desc="Municipalities", unit="municipality", bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}] {postfix}") as pbar:
        for idx, municipality_code in enumerate(url_municipalities, 1):
            pbar.set_postfix_str(f"Processing: {municipality_code}")
            pbar.update(0)  # Update display without incrementing
            
            try:
                municipality_items = fetch_municipality(municipality_code)
                print(f"\n[{idx}/{total_municipalities}] Fetched {len(municipality_items)} proposals from {municipality_code}")
                
                # Normalize all municipality proposals
                municipality_rows = [
                    normalize_for_db(item, municipality_code=municipality_code)
                    for item in municipality_items
                ]
                print(f"Normalized {len(municipality_rows)} {municipality_code} proposals")
                
                # Upsert this municipality's proposals immediately
                if municipality_rows:
                    print(f"Upserting {len(municipality_rows)} {municipality_code} proposals to Supabase...")
                    upsert_supabase(municipality_rows)
                    total_upserted += len(municipality_rows)
                    print(f"✓ Successfully saved {len(municipality_rows)} {municipality_code} proposals")
                else:
                    print(f"⚠ No proposals to upsert for {municipality_code}")
                
                pbar.set_postfix_str(f"✓ {municipality_code}")
                    
            except Exception as e:
                print(f"\n⚠ Error fetching {municipality_code} proposals: {e}")
                import traceback
                traceback.print_exc()
                pbar.set_postfix_str(f"⚠ {municipality_code}")
                # Continue with other municipalities if one fails
            
            # Increment progress bar after processing each municipality
            pbar.update(1)
    
    print(f"\n{'='*60}")
    print(f"Done! Total proposals upserted: {total_upserted}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
