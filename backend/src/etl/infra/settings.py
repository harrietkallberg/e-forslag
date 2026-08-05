# etl/infra/settings.py
import os
from dataclasses import dataclass
from dotenv import load_dotenv, find_dotenv

def load_env() -> None:
    """No-op in CI (no .env files exist there — GitHub injects secrets directly
    into os.environ). Loads from files when running locally."""
    local = find_dotenv(".env.local", usecwd=False)
    if local:
        load_dotenv(local)
    base = find_dotenv(".env", usecwd=False)
    if base:
        load_dotenv(base, override=False)

@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_service_role_key: str
    goteborg_api_key: str
    ai_gateway_api_key: str
    api_sync_url: str | None = None
    sync_token: str | None = None
    municipality_safe_name: str | None = None

def get_settings() -> Settings:
    load_env()
    required = {
        "SUPABASE_URL": os.environ.get("SUPABASE_URL"),
        "SUPABASE_SERVICE_ROLE_KEY": os.environ.get("SUPABASE_SERVICE_ROLE_KEY"),
        "GOTEBORG_API_KEY": os.environ.get("GOTEBORG_API_KEY"),
        "AI_GATEWAY_API_KEY": os.environ.get("AI_GATEWAY_API_KEY"),
    }
    missing = [name for name, val in required.items() if not val]
    if missing:
        raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")
    return Settings(
        supabase_url=required["SUPABASE_URL"],
        supabase_service_role_key=required["SUPABASE_SERVICE_ROLE_KEY"],
        goteborg_api_key=required["GOTEBORG_API_KEY"],
        ai_gateway_api_key=required["AI_GATEWAY_API_KEY"],
        api_sync_url=os.environ.get("API_SYNC_URL"),
        sync_token=os.environ.get("SYNC_TOKEN"),
        municipality_safe_name=os.environ.get("MUNICIPALITY_SAFE_NAME"),
    )