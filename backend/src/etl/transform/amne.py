"""What the sync enriches onto a Förslag: Ämne, the content hash, the embed queue.

**Classification is stood down (ADR 0017).** This module used to own a cosine
classifier that assigned Ämne to non-Göteborg Förslag from Göteborg-derived
prototypes (ADR 0003), a generated-summary stage in front of it, and a shadow
evaluation harness beside it. All three are gone. What remains is the part the
daily sync actually needs, and one embed pass to fill `embedding` once the text
is complete.

Two things still set Ämne, and neither is classification:

* **Göteborg mirrors its own `Gäller` label.** That is the Kommun's word for
  what its Förslag is about, copied across — see CONTEXT.md, which allows a
  Kommun-supplied topic label into Ämne.
* **Nothing assigns one to anybody else.** A non-Göteborg Förslag keeps
  whatever Ämne it already had and is given no new one. Those values are frozen
  at what the retired classifier left behind, which is worth remembering before
  trusting them.
"""

from __future__ import annotations

import hashlib
import logging
from typing import AbstractSet, List, Mapping, MutableMapping, Optional, Protocol, Sequence

from etl.load.proposals_store import embedding_is_non_empty
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME, is_goteborg_municipality

DEFAULT_EMBED_BATCH_SIZE = 100

#: Göteborg's own residual label. CONTEXT.md is explicit that it is *not* an
#: Ämne: "a Förslag labelled or classified as Övrigt/Annat has no Ämne". It was
#: previously only excluded from cosine assignment, which left the mirroring
#: path free to write it — 155 Göteborg rows carry it today, alongside 300
#: non-Göteborg rows the classifier assigned before the exclusion was fixed.
#: With the classifier gone, the rule belongs where labels enter Ämne at all.
#:
#: The spelling is Göteborg's, not ours, so the match is normalized: the next
#: drift in casing or padding is inert rather than silent. Göteborg introducing
#: a *new* residual label is anchored outside this file —
#: `tests/fixtures/goteborg_galler_vocabulary.json` tracks their label set and
#: `tests/etl/transform/test_amne_vocabulary.py` checks it against a real
#: corpus. Keep this set and that fixture in step.
RESIDUAL_AMNEN = frozenset({"Övrigt/Annat"})

_RESIDUAL_NORMALIZED = frozenset(label.strip().casefold() for label in RESIDUAL_AMNEN)

logger = logging.getLogger(__name__)


def is_residual_amne(label: object) -> bool:
    """True for a label that means "fits nowhere", which is never an Ämne."""
    return str(label or "").strip().casefold() in _RESIDUAL_NORMALIZED


def amne_from_concerns(concerns: object) -> Optional[str]:
    """A usable Gäller/concerns label as product Ämne, else None."""
    if concerns is None:
        return None
    label = str(concerns).strip()
    if not label or is_residual_amne(label):
        return None
    return label


def promote_amne_label(label: object, *, existing_labels: AbstractSet[str]) -> Optional[str]:
    """
    Return a new Göteborg Gäller label to insert into amnen, or None if known/blank.
    Vocab growth alone must not mass-reclassify existing rows.
    """
    normalized = amne_from_concerns(label)
    if normalized is None:
        return None
    if normalized in existing_labels:
        return None
    return normalized


def proposal_embed_text(
    *,
    title: object = None,
    summary: object = None,
    description: object = None,
    municipality_safe_name: object = None,
) -> str:
    """The canonical text an embedding is taken from: title, summary, body.

    One form for every Kommun. It previously forked, embedding a *generated*
    `classification_summary` for non-Göteborg Förslag because their description
    was assumed to be the long, messy side. With summarization retired there is
    nothing to fork on, and a single form is what keeps a Göteborg embedding and
    a Falun one comparable in the same vector space.
    """
    return "\n".join(
        [
            str(title or "").strip(),
            str(summary or "").strip(),
            str(description or "").strip(),
        ]
    )


def proposal_content_hash(
    *,
    title: object = None,
    summary: object = None,
    description: object = None,
) -> str:
    """Stable hash of the embed text, for change detection.

    **It is not evidence that anything was ever fetched.** It is recomputed on
    every sync from whatever text the row holds, including no text at all. ADR
    0013's detail skip reads a non-NULL hash as "details were fetched at least
    once", which is why 1,739 description-less Göteborg rows were skippable
    before ADR 0016. Do not add a second reader on that reading.
    """
    payload = proposal_embed_text(
        title=title, summary=summary, description=description
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _has_embedding(existing: Optional[Mapping]) -> bool:
    if not existing:
        return False
    if "embedding" in existing:
        return embedding_is_non_empty(existing.get("embedding"))
    return bool(existing.get("has_embedding"))


def prepare_sync_row(
    row: Mapping,
    *,
    existing: Optional[Mapping] = None,
    mirror_concerns: bool = False,
) -> dict:
    """Enrich a normalized Förslag row for sync: Ämne, content hash, embed queue.

    When `mirror_concerns` (Göteborg), Ämne always tracks the current Gäller,
    including clearing when it empties or turns residual. Non-Göteborg rows
    never copy `concerns` into Ämne and are no longer assigned one at all
    (ADR 0017) — `amne` is left off the row entirely so the upsert preserves
    whatever is stored.

    `needs_embed` is now one rule for every Kommun: the text changed, or there
    is no embedding yet. It used to be gated for non-Göteborg rows behind a
    generated summary that had to complete first — a gate that never opened, so
    all 6,005 of them sat at `summary_status = 'pending'` with `needs_embed`
    false and were never re-embedded. Retiring summarization retires the gate.

    Does not embed: that is `jobs.embed_proposals`, kept separate so the daily
    sync never fails on an embedding provider.
    """
    out: MutableMapping = dict(row)
    if mirror_concerns:
        out["amne"] = amne_from_concerns(out.get("concerns"))
    else:
        out.pop("amne", None)

    content_hash = proposal_content_hash(
        title=out.get("title"),
        summary=out.get("summary"),
        description=out.get("description"),
    )
    out["content_hash"] = content_hash
    text_changed = (existing or {}).get("content_hash") != content_hash

    # Preserve an already-queued flag across sync retries — only the embed pass
    # clears `needs_embed`, so a sync that runs twice before it does must not
    # drop the queue on the floor.
    out["needs_embed"] = bool(
        text_changed
        or not _has_embedding(existing)
        or (existing or {}).get("needs_embed")
    )

    # Sync must not clear a persisted embedding.
    out.pop("embedding", None)
    return dict(out)


def collect_promotions(
    rows: Sequence[Mapping],
    *,
    existing_labels: AbstractSet[str],
) -> list:
    """Distinct new Gäller labels from sync rows to insert into amnen."""
    promoted = []
    seen = set(existing_labels)
    for row in rows:
        label = promote_amne_label(row.get("concerns"), existing_labels=seen)
        if label is None:
            continue
        promoted.append(label)
        seen.add(label)
    return promoted


class Embedder(Protocol):
    def embed_many(self, texts: Sequence[str]) -> List[List[float]]:
        ...


def embed_texts(embedder: Embedder, texts: Sequence[str]) -> List[List[float]]:
    """One batch of texts to vectors, normalizing whatever the adapter returns."""
    if not texts:
        return []
    return [list(vector) for vector in embedder.embed_many(list(texts))]


__all__ = [
    "DEFAULT_EMBED_BATCH_SIZE",
    "GBG_MUNICIPALITY_SAFE_NAME",
    "RESIDUAL_AMNEN",
    "Embedder",
    "amne_from_concerns",
    "collect_promotions",
    "embed_texts",
    "is_goteborg_municipality",
    "is_residual_amne",
    "prepare_sync_row",
    "promote_amne_label",
    "proposal_content_hash",
    "proposal_embed_text",
]
