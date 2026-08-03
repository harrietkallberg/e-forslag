"""Separate Ämne embed/classify job (ADR 0003) — not part of daily sync success."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from src.amne import DEFAULT_CLASSIFY_THRESHOLD, run_embed_classify
from src.amnen_store import SupabaseAmnenStore
from src.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder
from src.reconcile import SupabaseProposalsStore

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


def main():
    _load_env()
    supabase = create_client(_require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY"))
    proposals = SupabaseProposalsStore(supabase)
    amnen = SupabaseAmnenStore(supabase)
    embedder = GatewayEmbedder(
        _require("AI_GATEWAY_API_KEY"),
        model=os.environ.get("AMNE_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
    )
    threshold = float(os.environ.get("AMNE_CLASSIFY_THRESHOLD") or DEFAULT_CLASSIFY_THRESHOLD)

    result = run_embed_classify(
        proposals,
        amnen,
        embedder,
        threshold=threshold,
        exemplar_rows=proposals.list_gbg_exemplars(),
    )
    logger.info(
        "Ämne embed/classify done. embedded=%s classified=%s prototypes_updated=%s",
        result.embedded,
        result.classified,
        result.prototypes_updated,
    )


if __name__ == "__main__":
    main()
