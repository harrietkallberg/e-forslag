import os
from dotenv import load_dotenv
from tqdm import tqdm
from supabase import create_client
from pathlib import Path
import logging

# --- Environment Setup ---
env_path = Path(__file__).parent / ".env.local"
load_dotenv(dotenv_path=env_path)
# Set the global level to INFO so YOUR logs show up
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

from src.helpers import fetch_municipality_context, apply_standardized_decision
from src.normalize import normalize_for_db
from src.gbg_fetch import fetch_goteborg_unified
from src.url_fetch import fetch_municipality

supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])

def main():
    # 1. Get municipalities
    mun_resp = supabase.table("municipalities").select("*").eq("in_system", True).execute()
    active_municipalities = mun_resp.data
    total_upserted = 0

    # The progress bar handles the "Overall" view
    pbar = tqdm(active_municipalities, desc="Syncing Municipalities", unit="mun")

    for mun in pbar:
        safe_name = mun['safe_name']
        proper_name = mun.get('name', safe_name)
        
        try:
            # 2. Get DB Context
            context = fetch_municipality_context(supabase, safe_name)
            
            # 3. Fetch
            if "goteborg" in safe_name:
                raw_items = fetch_goteborg_unified(os.environ["GOTEBORG_API_KEY"])
            else:
                raw_items = fetch_municipality(safe_name, urls=mun)

            # 4. Normalize
            rows_to_save = []
            for item in raw_items:
                row = normalize_for_db(
                    item,
                    municipality_safe_name=safe_name,
                    base_url=mun.get("base_url"),
                )
                row = apply_standardized_decision(row, context)
                rows_to_save.append(row)

            # 5. DB Upsert
            if rows_to_save:
                # Use .execute() to get the response back
                res = supabase.table("proposals").upsert(
                    rows_to_save, on_conflict="municipality_safe_name,matter_id"
                ).execute()
                
                # 'res' is a PostgrestResponse. It doesn't have a .status_code directly, 
                # but it exists if the execute() didn't raise an exception.
                count = len(rows_to_save)
                total_upserted += count
                
                # tqdm.write ensures the log doesn't break the progress bar
                tqdm.write(f"✅ {proper_name}: {count} proposals synced [HTTP 201/200]")
            else:
                tqdm.write(f"🔍 {proper_name}: No new data found.")

        except Exception as e:
            # Catch the error and print the status if it's a Supabase error
            status_msg = ""
            if hasattr(e, 'code'): status_msg = f" (Code: {e.code})"
            tqdm.write(f"❌ {proper_name}: Failed to sync{status_msg}. Error: {e}")

    print(f"\n✨ Done. Total {total_upserted} proposals synchronized.")

if __name__ == "__main__":
    main()