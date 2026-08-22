"""Separate Ämne summarize/embed/classify job (ADR 0003) — not part of daily sync success."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from etl.transform.amne import (
    DEFAULT_CLASSIFY_THRESHOLD,
    DEFAULT_EMBED_BATCH_SIZE,
    run_amne_pipeline,
)
from etl.transform.amne_shadow_report import render_shadow_report

from etl.infra.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder
from etl.infra.settings import load_env
from etl.infra.summarizer import AnthropicSummarizer
from etl.infra.supabase_client import create_service_client

from etl.load.proposals_store import SupabaseProposalsStore
from etl.load.amnen_store import SupabaseAmnenStore
from etl.load.shadow_evaluations_store import SupabaseShadowEvaluationStore

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


def _truthy(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in {"1", "true", "yes", "on"}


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
    load_env()
    supabase = create_service_client(
        _require("SUPABASE_URL"), _require("SUPABASE_SERVICE_ROLE_KEY")
    )
    proposals = SupabaseProposalsStore(supabase)
    amnen = SupabaseAmnenStore(supabase)
    embedder = GatewayEmbedder(
        _require("AI_GATEWAY_API_KEY"),
        model=os.environ.get("AMNE_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
    )
    summarizer = AnthropicSummarizer(_require("ANTHROPIC_API_KEY"))
    threshold = float(os.environ.get("AMNE_CLASSIFY_THRESHOLD") or DEFAULT_CLASSIFY_THRESHOLD)
    batch_size = int(os.environ.get("AMNE_EMBED_BATCH_SIZE") or DEFAULT_EMBED_BATCH_SIZE)
    shadow = _truthy("AMNE_SHADOW_MODE")
    evaluations = SupabaseShadowEvaluationStore(supabase) if shadow else None

    result = run_amne_pipeline(
        proposals,
        amnen,
        embedder,
        summarizer=summarizer,
        threshold=threshold,
        batch_size=batch_size,
        exemplar_rows=proposals.list_gbg_exemplars(),
        on_progress=_progress_logger,
        shadow=shadow,
        evaluations=evaluations,
    )
    logger.info(
        "Ämne pipeline done. shadow=%s summarized=%s embedded=%s classified=%s prototypes_updated=%s",
        shadow,
        result.summarized,
        result.embedded,
        result.classified,
        result.prototypes_updated,
    )
    if shadow and evaluations is not None:
        report = render_shadow_report(evaluations.list_all(), threshold=threshold)
        report_path = Path(
            os.environ.get("AMNE_SHADOW_REPORT_PATH") or "amne-shadow-review.md"
        )
        report_path.write_text(report, encoding="utf-8")
        logger.info("Wrote shadow review report to %s", report_path.resolve())


if __name__ == "__main__":
    main()
