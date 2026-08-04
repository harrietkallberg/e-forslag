"""Separate Ämne embed/classify job (ADR 0003) — not part of daily sync success."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from etl.transform.amne import DEFAULT_CLASSIFY_THRESHOLD, DEFAULT_EMBED_BATCH_SIZE, run_embed_classify

from etl.infra.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder
from etl.infra.supabase_client import create_service_client

from etl.load.proposals_store import SupabaseProposalsStore
from etl.load.amnen_store import SupabaseAmnenStore
from etl.load.reconcile import SupabaseProposalsStore

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _load_env():
    backend_dir = Path(__file__).parent.parent.parent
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


def _progress_logger(done: int, total: int, phase: str) -> None:
    if total <= 0:
        return
    # Embed already advances per batch; classify is per-row — throttle that.
    if phase == "classify" and done != total:
        step = max(1, total // 10)
        if done % step != 0:
            return
    pct = 100.0 * done / total
    logger.info("%s %s/%s (%.0f%%)", phase, done, total, pct)


def main():
    _load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )
    proposals = SupabaseProposalsStore(supabase)
    amnen = SupabaseAmnenStore(supabase)
    embedder = GatewayEmbedder(
        _require("AI_GATEWAY_API_KEY"),
        model=os.environ.get("AMNE_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
    )
    threshold = float(os.environ.get("AMNE_CLASSIFY_THRESHOLD") or DEFAULT_CLASSIFY_THRESHOLD)
    batch_size = int(os.environ.get("AMNE_EMBED_BATCH_SIZE") or DEFAULT_EMBED_BATCH_SIZE)

    result = run_embed_classify(
        proposals,
        amnen,
        embedder,
        threshold=threshold,
        batch_size=batch_size,
        exemplar_rows=proposals.list_gbg_exemplars(),
        on_progress=_progress_logger,
    )
    logger.info(
        "Ämne embed/classify done. embedded=%s classified=%s prototypes_updated=%s",
        result.embedded,
        result.classified,
        result.prototypes_updated,
    )


if __name__ == "__main__":
    main()
