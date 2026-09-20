"""One embed pass over the Förslag whose text has moved (ADR 0017).

This replaces the embed/classify/summarize job. It does one thing: take every
row the sync flagged `needs_embed`, turn its title + summary + description into
a vector, and store it. No Ämne is assigned, no summary is generated, no
prototype is rebuilt, and nothing is compared against a shadow.

It stays a separate job for the reason ADR 0003 gave and ADR 0017 keeps: the
daily sync must not fail because an embedding provider is down. A sync that
lands rows and queues them is a success; the vectors follow whenever this runs.

**Run it after the text is complete, not before.** An embedding taken from a
Förslag whose description has not landed yet is a vector of its title, and it
will not be recomputed until something moves the text again. That is the whole
sequencing rule around the Göteborg backfill (ADR 0016).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from etl.infra.db import connect, database_url, load_env
from etl.infra.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder
from etl.load.proposals_store import NeonProposalsStore, embedding_is_non_empty
from etl.transform.amne import (
    DEFAULT_EMBED_BATCH_SIZE,
    embed_texts,
    proposal_embed_text,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmbedResult:
    embedded: int
    skipped_without_text: int


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def run_embed_pass(
    proposals,
    embedder,
    *,
    batch_size: int = DEFAULT_EMBED_BATCH_SIZE,
    on_progress=None,
) -> EmbedResult:
    """Embed every queued row, in batches, clearing `needs_embed` as it goes.

    A row with no text at all is not sent to the provider and not counted as
    embedded — but its `needs_embed` is left *set*, so it comes back next run
    rather than being quietly written off. An empty Förslag is usually one
    whose detail page has not been read yet, which is a temporary state.
    """
    queued = [row for row in proposals.list_needing_embed()]
    embeddable, without_text = [], 0
    for row in queued:
        text = proposal_embed_text(
            title=row.get("title"),
            summary=row.get("summary"),
            description=row.get("description"),
            municipality_safe_name=row.get("municipality_safe_name"),
        )
        if not text.strip():
            without_text += 1
            continue
        embeddable.append((row, text))

    embedded = 0
    total = len(embeddable)
    for start in range(0, total, batch_size):
        batch = embeddable[start : start + batch_size]
        vectors = embed_texts(embedder, [text for _row, text in batch])

        # A batch is positional: vector *i* belongs to row *i*. A provider that
        # returns a different number of vectors than it was given texts has
        # dropped or added one somewhere, and every vector after that point may
        # belong to the wrong Förslag. `zip` would truncate silently and write
        # those misalignments, so refuse the batch instead. The rows stay
        # queued, which is the recoverable outcome.
        if len(vectors) != len(batch):
            raise RuntimeError(
                f"Embedder returned {len(vectors)} vectors for {len(batch)} texts; "
                "refusing to write a batch that may be misaligned."
            )

        for (row, _text), vector in zip(batch, vectors):
            # An empty vector is not an embedding. Writing one would clear
            # `needs_embed` and, because nothing recomputes until the source
            # text moves, strand that Förslag with no vector indefinitely.
            if not embedding_is_non_empty(vector):
                logger.warning(
                    "Empty vector for %s/%s — leaving it queued.",
                    row.get("municipality_safe_name"),
                    row.get("matter_id"),
                )
                continue
            proposals.patch_matter(
                row["municipality_safe_name"],
                row["matter_id"],
                {"embedding": vector, "needs_embed": False},
            )
            embedded += 1
        if on_progress is not None:
            on_progress(min(start + batch_size, total), total)

    return EmbedResult(embedded=embedded, skipped_without_text=without_text)


def _progress(done: int, total: int) -> None:
    logger.info("Embedded %s/%s", done, total)


def main() -> None:
    load_env()
    embedder = GatewayEmbedder(
        _require("AI_GATEWAY_API_KEY"),
        model=os.environ.get("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
    )
    with connect(database_url()) as conn:
        result = run_embed_pass(
            NeonProposalsStore(conn), embedder, on_progress=_progress
        )
    logger.info(
        "Done. Embedded %s Förslag; %s left queued for want of text.",
        result.embedded,
        result.skipped_without_text,
    )


if __name__ == "__main__":
    main()
