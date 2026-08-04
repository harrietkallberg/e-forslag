"""Ämne: Mitt Förslag-owned field on Förslag (ADR 0003)."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import AbstractSet, Callable, Mapping, MutableMapping, Optional, Protocol, Sequence

DEFAULT_CLASSIFY_THRESHOLD = 0.55
DEFAULT_EMBED_BATCH_SIZE = 100

# Canonical Göteborg id for Ämne pipeline (ADR 0003 / #38). Exact match only —
# never substring, never bare `goteborg` (map drift is #41).
GBG_MUNICIPALITY_SAFE_NAME = "goteborg-1480"

# Residual Göteborg Gäller label — not a topic centroid. Mirror from concerns only;
# never assign via cosine (ADR 0003: null on weak/unknown, not a junk drawer).
COSINE_EXCLUDED_AMNEN = frozenset({"Övrigt/annat"})


def is_goteborg_municipality(safe_name: object) -> bool:
    return str(safe_name or "") == GBG_MUNICIPALITY_SAFE_NAME


def amne_from_concerns(concerns: object) -> Optional[str]:
    """Copy a usable Gäller/concerns label into product Ämne, else None."""
    if concerns is None:
        return None
    label = str(concerns).strip()
    return label or None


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
) -> str:
    """Canonical text used for content hash and embedding."""
    parts = [
        str(title or "").strip(),
        str(summary or "").strip(),
        str(description or "").strip(),
    ]
    return "\n".join(parts)


def proposal_content_hash(
    *,
    title: object = None,
    summary: object = None,
    description: object = None,
) -> str:
    """Stable hash of title + summary/description for change detection."""
    payload = proposal_embed_text(
        title=title, summary=summary, description=description
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _has_embedding(existing: Optional[Mapping]) -> bool:
    if not existing:
        return False
    embedding = existing.get("embedding")
    if embedding is None:
        return False
    if isinstance(embedding, Sequence) and not isinstance(embedding, (str, bytes)):
        return len(embedding) > 0
    return bool(embedding)


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def classify_amne(
    embedding: Sequence[float],
    prototypes: Mapping[str, Sequence[float]],
    *,
    threshold: float = DEFAULT_CLASSIFY_THRESHOLD,
) -> Optional[str]:
    """Nearest specific Ämne prototype strictly above threshold; else null.

    Residual labels in ``COSINE_EXCLUDED_AMNEN`` (e.g. Övrigt/annat) are skipped —
    they are not topic centroids and must only come from Göteborg Gäller.
    """
    best_label: Optional[str] = None
    best_score = float("-inf")
    for label, prototype in prototypes.items():
        if label in COSINE_EXCLUDED_AMNEN or not prototype:
            continue
        score = cosine_similarity(embedding, prototype)
        if score > best_score:
            best_score = score
            best_label = label
    if best_label is None or best_score <= threshold:
        return None
    return best_label


def mean_prototype(embeddings: Sequence[Sequence[float]]) -> Optional[list]:
    """Mean vector of Göteborg exemplars for one Ämne label."""
    usable = [list(e) for e in embeddings if e]
    if not usable:
        return None
    dim = len(usable[0])
    if any(len(e) != dim for e in usable):
        raise ValueError("Exemplar embeddings must share the same dimension")
    return [sum(e[i] for e in usable) / len(usable) for i in range(dim)]


def prepare_sync_row(
    row: Mapping,
    *,
    existing: Optional[Mapping] = None,
    mirror_concerns: bool = False,
) -> dict:
    """
    Enrich a normalized Förslag row for sync: when mirror_concerns (Göteborg),
    amne always tracks current Gäller — including clearing when empty. Non-Göteborg
    rows never copy concerns into amne. Mark needs_embed when text is new/changed,
    embedding is missing, or Göteborg Gäller was cleared (classify queue).
    Does not embed or classify (separate job).
    """
    out: MutableMapping = dict(row)
    amne = amne_from_concerns(out.get("concerns"))
    if mirror_concerns:
        # Göteborg: product Ämne always tracks current Gäller (including clear).
        out["amne"] = amne
    else:
        # Non-Göteborg: never copy source concerns into Ämne — classify job assigns.
        out.pop("amne", None)

    content_hash = proposal_content_hash(
        title=out.get("title"),
        summary=out.get("summary"),
        description=out.get("description"),
    )
    out["content_hash"] = content_hash
    previous_hash = (existing or {}).get("content_hash")
    text_changed = previous_hash != content_hash
    # Preserve an already-queued flag across sync retries — only the embed/
    # classify job clears needs_embed (ADR 0003 separable-job retry).
    needs_embed = bool(
        text_changed
        or not _has_embedding(existing)
        or (existing or {}).get("needs_embed")
    )
    if mirror_concerns and amne is None and _has_embedding(existing):
        # Gäller cleared: keep embedding, but queue job so cosine can assign.
        needs_embed = True
    out["needs_embed"] = needs_embed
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
    def embed(self, text: str) -> Sequence[float]: ...


def _embed_texts(embedder: Embedder, texts: Sequence[str]) -> list[list[float]]:
    embed_many = getattr(embedder, "embed_many", None)
    if callable(embed_many):
        return [list(v) for v in embed_many(texts)]
    return [list(embedder.embed(text)) for text in texts]


class AmnenStore(Protocol):
    def list_all(self) -> Sequence[Mapping]: ...

    def upsert_label(self, label: str, *, prototype: Optional[Sequence[float]] = None) -> None: ...


class EmbedClassifyProposals(Protocol):
    def list_needing_embed(self) -> Sequence[Mapping]: ...

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None: ...


@dataclass(frozen=True)
class EmbedClassifyResult:
    embedded: int
    classified: int
    prototypes_updated: int = 0


class MemoryAmnenStore:
    """In-memory amnen adapter for tests."""

    def __init__(self, seed: Sequence[Mapping] | None = None):
        self._rows: dict[str, dict] = {}
        for row in seed or []:
            self._rows[str(row["label"])] = dict(row)

    def list_all(self) -> list[dict]:
        return [dict(row) for row in self._rows.values()]

    def list_labels(self) -> list[str]:
        return sorted(self._rows.keys())

    def upsert_label(self, label: str, *, prototype: Optional[Sequence[float]] = None) -> None:
        existing = dict(self._rows.get(label) or {"label": label})
        if prototype is not None:
            existing["prototype"] = list(prototype)
        self._rows[label] = existing

    def get(self, label: str) -> Optional[dict]:
        row = self._rows.get(label)
        return dict(row) if row is not None else None


def refresh_missing_prototypes(
    amnen: AmnenStore,
    exemplar_rows: Sequence[Mapping],
) -> int:
    """
    Build mean prototypes for amnen labels that lack one, from Göteborg
    exemplars (concerns == label) that already have embeddings.
    """
    by_label: dict[str, list] = {}
    for row in exemplar_rows:
        label = amne_from_concerns(row.get("concerns"))
        embedding = row.get("embedding")
        if label is None or not _has_embedding(row):
            continue
        by_label.setdefault(label, []).append(embedding)

    updated = 0
    for row in amnen.list_all():
        label = str(row["label"])
        if row.get("prototype"):
            continue
        prototype = mean_prototype(by_label.get(label, []))
        if prototype is None:
            continue
        amnen.upsert_label(label, prototype=prototype)
        updated += 1
    return updated


def run_embed_classify(
    proposals: EmbedClassifyProposals,
    amnen: AmnenStore,
    embedder: Embedder,
    *,
    threshold: float = DEFAULT_CLASSIFY_THRESHOLD,
    batch_size: int = DEFAULT_EMBED_BATCH_SIZE,
    exemplar_rows: Optional[Sequence[Mapping]] = None,
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> EmbedClassifyResult:
    """
    Separate job: embed queued Förslag; classify only when Ämne did not come
    from Göteborg Gäller. Prototypes are refreshed from exemplars before
    classify so a first run can seed vocab then assign. Sync success must not
    depend on this (ADR 0003).
    """
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")

    def report(done: int, total: int, phase: str) -> None:
        if on_progress is not None:
            on_progress(done, total, phase)

    embedded = 0
    classified = 0
    freshly_embedded: list[dict] = []
    queued = list(proposals.list_needing_embed())
    to_embed: list[Mapping] = []

    for row in queued:
        if _has_embedding(row):
            freshly_embedded.append(dict(row))
            continue
        to_embed.append(row)

    embed_total = len(to_embed)
    for start in range(0, embed_total, batch_size):
        batch_rows = to_embed[start : start + batch_size]
        texts = [
            proposal_embed_text(
                title=row.get("title"),
                summary=row.get("summary"),
                description=row.get("description"),
            )
            for row in batch_rows
        ]
        vectors = _embed_texts(embedder, texts)
        for row, embedding in zip(batch_rows, vectors):
            municipality = str(row["municipality_safe_name"])
            matter_id = str(row["matter_id"])
            # Keep needs_embed true until classify (or GBG concerns skip) finishes
            # so a mid-job failure can retry (ADR 0003).
            proposals.patch_matter(municipality, matter_id, {"embedding": embedding})
            freshly_embedded.append({**dict(row), "embedding": embedding})
            embedded += 1
        report(embedded, embed_total, "embed")

    exemplars = list(exemplar_rows or []) + [
        row
        for row in freshly_embedded
        if is_goteborg_municipality(row.get("municipality_safe_name"))
        and amne_from_concerns(row.get("concerns")) is not None
    ]
    prototypes_updated = refresh_missing_prototypes(amnen, exemplars)

    prototypes = {
        str(row["label"]): row.get("prototype")
        for row in amnen.list_all()
        if row.get("label") and row.get("prototype")
    }

    classify_total = len(freshly_embedded)
    classify_done = 0
    for row in freshly_embedded:
        municipality = str(row["municipality_safe_name"])
        matter_id = str(row["matter_id"])
        # Only Göteborg Gäller is a source label — non-GBG concerns still classify.
        if is_goteborg_municipality(municipality) and amne_from_concerns(
            row.get("concerns")
        ) is not None:
            proposals.patch_matter(municipality, matter_id, {"needs_embed": False})
            classify_done += 1
            report(classify_done, classify_total, "classify")
            continue
        assigned = classify_amne(row["embedding"], prototypes, threshold=threshold)
        proposals.patch_matter(
            municipality,
            matter_id,
            {"amne": assigned, "needs_embed": False},
        )
        classified += 1
        classify_done += 1
        report(classify_done, classify_total, "classify")

    return EmbedClassifyResult(
        embedded=embedded,
        classified=classified,
        prototypes_updated=prototypes_updated,
    )
