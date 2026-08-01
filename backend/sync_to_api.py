import os
import logging
from pathlib import Path

import requests
from dotenv import load_dotenv
from supabase import create_client
from tqdm import tqdm

from src.helpers import fetch_municipality_context, apply_standardized_decision
from src.normalize import normalize_for_db
from src.gbg_fetch import fetch_goteborg_unified
from src.url_fetch import fetch_municipality


logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _load_env():
    backend_dir = Path(__file__).parent
    env_local_path = backend_dir / ".env.local"
    env_path = backend_dir / ".env"
    if env_local_path.exists():
        load_dotenv(env_local_path)
    elif env_path.exists():
        load_dotenv(env_path)


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


def resolve_write_mode(api_sync_url, sync_token):
    """
    Prefer HTTP admin-sync when both API_SYNC_URL and SYNC_TOKEN are set.
    Otherwise write with the Supabase service role (what CI already has).
    """
    url = (api_sync_url or "").strip()
    token = (sync_token or "").strip()
    if url and token:
        return "api"
    return "direct"


def post_rows(api_sync_url: str, token: str, municipality_safe_name: str, rows: list[dict]) -> None:
    resp = requests.post(
        api_sync_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={"municipality_safe_name": municipality_safe_name, "rows": rows},
        timeout=60,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"API sync failed ({resp.status_code}): {resp.text}")


def upsert_rows_direct(supabase, rows: list[dict]) -> None:
    supabase.table("proposals").upsert(
        rows, on_conflict="municipality_safe_name,matter_id"
    ).execute()


def main():
    _load_env()

    supabase_url = _require("SUPABASE_URL")
    supabase_key = _require("SUPABASE_SERVICE_ROLE_KEY")
    api_sync_url = (os.environ.get("API_SYNC_URL") or "").strip()
    sync_token = (os.environ.get("SYNC_TOKEN") or "").strip()
    only_municipality = (os.environ.get("MUNICIPALITY_SAFE_NAME") or "").strip() or None
    mode = resolve_write_mode(api_sync_url, sync_token)

    # Only required if Göteborg is in_system; keep strict to avoid silent partial syncs.
    goteborg_api_key = os.environ.get("GOTEBORG_API_KEY")

    if mode == "api":
        logger.info("Write mode: API admin-sync (%s)", api_sync_url)
    else:
        if api_sync_url or sync_token:
            logger.warning(
                "API_SYNC_URL/SYNC_TOKEN incomplete; falling back to direct Supabase upsert"
            )
        else:
            logger.info("Write mode: direct Supabase upsert (API_SYNC_URL unset)")

    supabase = create_client(supabase_url, supabase_key)

    mun_resp = (
        supabase.table("municipalities")
        .select("*")
        .eq("in_system", True)
        .execute()
    )
    municipalities = mun_resp.data or []
    if not municipalities:
        logger.info("No municipalities with in_system=true found; nothing to sync.")
        return
    if only_municipality:
        municipalities = [m for m in municipalities if m.get("safe_name") == only_municipality]
        if not municipalities:
            logger.info("No in_system municipality matched MUNICIPALITY_SAFE_NAME=%s", only_municipality)
            return

    total_rows = 0
    failures = 0
    pbar = tqdm(municipalities, desc="Syncing municipalities", unit="mun")

    for mun in pbar:
        safe_name = mun["safe_name"]
        proper_name = mun.get("proper_name") or mun.get("name") or safe_name
        try:
            context = fetch_municipality_context(supabase, safe_name)

            if "goteborg" in safe_name:
                if not goteborg_api_key:
                    raise ValueError("GOTEBORG_API_KEY is required to sync Göteborg")
                raw_items = fetch_goteborg_unified(goteborg_api_key)
            else:
                raw_items = fetch_municipality(safe_name, urls=mun)

            rows_to_save = []
            for item in raw_items:
                row = normalize_for_db(
                    item,
                    municipality_safe_name=safe_name,
                    base_url=mun.get("base_url"),
                )
                row = apply_standardized_decision(row, context)
                rows_to_save.append(row)

            if rows_to_save:
                if mode == "api":
                    post_rows(api_sync_url, sync_token, safe_name, rows_to_save)
                else:
                    upsert_rows_direct(supabase, rows_to_save)
                count = len(rows_to_save)
                total_rows += count
                tqdm.write(f"✅ {proper_name}: {count} proposals synced ({mode})")
            else:
                tqdm.write(f"🔍 {proper_name}: No data found.")
        except Exception as e:
            failures += 1
            tqdm.write(f"❌ {proper_name}: Sync failed. Error: {e}")

    logger.info("Done. Total proposals synced: %s (failures=%s)", total_rows, failures)
    if failures:
        raise SystemExit(f"{failures} municipalities failed to sync")


if __name__ == "__main__":
    main()
