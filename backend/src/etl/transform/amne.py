"""Ämne: Mitt Förslag-owned field on Förslag (ADR 0003)."""

from __future__ import annotations

import hashlib
import logging
import math
from dataclasses import dataclass
from typing import AbstractSet, Callable, Mapping, MutableMapping, Optional, Protocol, Sequence

from etl.load.amnen_store import MemoryAmnenStore
from etl.load.proposals_store import embedding_is_non_empty
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME, is_goteborg_municipality

DEFAULT_CLASSIFY_THRESHOLD = 0.55
DEFAULT_EMBED_BATCH_SIZE = 100
CURRENT_SUMMARY_VERSION = 1
MAX_SUMMARY_ATTEMPTS = 2
SUMMARY_STATUS_PENDING = "pending"
SUMMARY_STATUS_COMPLETE = "complete"
SUMMARY_STATUS_UNSUMMARIZABLE = "unsummarizable"
SUMMARY_STATUS_ERROR = "error"

# Residual Göteborg Gäller label — not a topic centroid. Mirror from concerns only;
# never assign via cosine (ADR 0003: null on weak/unknown, not a junk drawer).
#
# The spelling is Göteborg's, not ours: this is a string match against data the
# Kommun writes, and it is correct only while it matches. It did not. The
# constant read "Övrigt/annat" against a corpus that says "Övrigt/Annat", so the
# exclusion never fired and 300 non-Göteborg Förslag across 44 Kommuner were
# cosine-assigned the junk drawer. The match below is normalized, so the next
# drift in casing or padding is inert rather than silent.
#
# The other failure — Göteborg introducing a *new* residual label, which ADR
# 0003 expects — is anchored outside this file:
# `tests/fixtures/goteborg_galler_vocabulary.json` tracks Göteborg's label set,
# `tests/etl/transform/test_amne.py` asserts this frozenset against its residual
# labels in CI, and `tests/etl/transform/test_amne_vocabulary.py` checks the
# fixture against a real corpus. Keep this set and the fixture in step.
RESIDUAL_AMNE = "Övrigt/Annat"
COSINE_EXCLUDED_AMNEN = frozenset({RESIDUAL_AMNE})

_COSINE_EXCLUDED_NORMALIZED = frozenset(
    label.strip().casefold() for label in COSINE_EXCLUDED_AMNEN
)


def is_cosine_excluded(label: str) -> bool:
    """True for a residual label cosine must never assign (ADR 0003)."""
    return label.strip().casefold() in _COSINE_EXCLUDED_NORMALIZED


logger = logging.getLogger(__name__)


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
    municipality_safe_name: object = None,
    classification_summary: object = None,
) -> str:
    """Canonical embedding text: GBG title+source summary+description; else title+classification_summary."""
    if is_goteborg_municipality(municipality_safe_name):
        parts = [
            str(title or "").strip(),
            str(summary or "").strip(),
            str(description or "").strip(),
        ]
        return "\n".join(parts)
    if classification_summary is not None:
        return "\n".join(
            [
                str(title or "").strip(),
                str(classification_summary or "").strip(),
            ]
        )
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


def proposal_summary_source_hash(
    *,
    title: object = None,
    description: object = None,
) -> str:
    """Hash of title + description for generated-summary invalidation."""
    payload = "\n".join(
        [
            str(title or "").strip(),
            str(description or "").strip(),
        ]
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _has_embedding(existing: Optional[Mapping]) -> bool:
    if not existing:
        return False
    if "embedding" in existing:
        return embedding_is_non_empty(existing.get("embedding"))
    return bool(existing.get("has_embedding"))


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

    Residual labels in ``COSINE_EXCLUDED_AMNEN`` (Övrigt/Annat) are skipped —
    they are not topic centroids and must only come from Göteborg Gäller.
    """
    assigned, _score = classify_amne_scored(
        embedding, prototypes, threshold=threshold
    )
    return assigned


def classify_amne_scored(
    embedding: Sequence[float],
    prototypes: Mapping[str, Sequence[float]],
    *,
    threshold: float = DEFAULT_CLASSIFY_THRESHOLD,
) -> tuple[Optional[str], Optional[float]]:
    """Nearest specific Ämne and its cosine score; assigned label is null at/under threshold."""
    best_label: Optional[str] = None
    best_score = float("-inf")
    for label, prototype in prototypes.items():
        if is_cosine_excluded(label) or not prototype:
            continue
        score = cosine_similarity(embedding, prototype)
        if score > best_score:
            best_score = score
            best_label = label
    if best_label is None or best_score == float("-inf"):
        return None, None
    assigned = best_label if best_score > threshold else None
    return assigned, best_score


def mean_prototype(embeddings: Sequence[Sequence[float]]) -> Optional[list]:
    """Mean vector of Göteborg exemplars for one Ämne label."""
    usable = [list(e) for e in embeddings if e]
    if not usable:
        return None
    dim = len(usable[0])
    if any(len(e) != dim for e in usable):
        raise ValueError("Exemplar embeddings must share the same dimension")
    return [sum(e[i] for e in usable) / len(usable) for i in range(dim)]


def _apply_non_goteborg_summary_queue(
    out: MutableMapping,
    *,
    existing: Optional[Mapping],
) -> None:
    source_hash = proposal_summary_source_hash(
        title=out.get("title"),
        description=out.get("description"),
    )
    out["summary_source_hash"] = source_hash
    previous = existing or {}
    previous_hash = previous.get("summary_source_hash")
    previous_version = previous.get("summary_version")
    previous_status = previous.get("summary_status")
    source_or_version_changed = (
        previous_hash != source_hash or previous_version != CURRENT_SUMMARY_VERSION
    )

    if source_or_version_changed or previous_status not in {
        SUMMARY_STATUS_COMPLETE,
        SUMMARY_STATUS_UNSUMMARIZABLE,
        SUMMARY_STATUS_ERROR,
        SUMMARY_STATUS_PENDING,
    }:
        out["summary_status"] = SUMMARY_STATUS_PENDING
        out["summary_attempts"] = 0
        out["summary_version"] = CURRENT_SUMMARY_VERSION
        out["classification_summary"] = None
        out["public_summary"] = None
        out["summary_status_reason"] = None
        out["needs_embed"] = False
        return

    out["summary_status"] = previous_status
    out["summary_attempts"] = previous.get("summary_attempts") or 0
    out["summary_version"] = CURRENT_SUMMARY_VERSION
    if previous_status == SUMMARY_STATUS_PENDING:
        out["needs_embed"] = False
        return
    if previous_status == SUMMARY_STATUS_COMPLETE:
        out["needs_embed"] = bool(
            not _has_embedding(existing) or previous.get("needs_embed")
        )
        return
    out["needs_embed"] = False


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
    goteborg = mirror_concerns or is_goteborg_municipality(
        out.get("municipality_safe_name")
    )

    if goteborg:
        # Preserve an already-queued flag across sync retries — only the embed/
        # classify job clears needs_embed (ADR 0003 separable-job retry).
        needs_embed = bool(
            text_changed
            or not _has_embedding(existing)
            or (existing or {}).get("needs_embed")
        )
        if amne is None and _has_embedding(existing):
            # Gäller cleared: keep embedding, but queue job so cosine can assign.
            needs_embed = True
        out["needs_embed"] = needs_embed
    else:
        _apply_non_goteborg_summary_queue(out, existing=existing)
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

    def list_needing_summary(self) -> Sequence[Mapping]: ...

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None: ...


class ShadowEvaluations(Protocol):
    def upsert_evaluation(self, row: Mapping) -> None: ...


@dataclass(frozen=True)
class SummaryResult:
    can_summarize: bool
    classification_summary: Optional[str]
    public_summary: Optional[str]
    summary_status_reason: Optional[str]


class Summarizer(Protocol):
    def summarize(self, *, title: str, description: str) -> SummaryResult: ...


@dataclass(frozen=True)
class EmbedClassifyResult:
    embedded: int
    classified: int
    prototypes_updated: int = 0
    summarized: int = 0


def refresh_missing_prototypes(
    amnen: AmnenStore,
    exemplar_rows: Sequence[Mapping],
) -> int:
    """
    Build mean prototypes for amnen labels that lack one, from Göteborg
    exemplars (concerns == label) that already have embeddings.
    """
    return _write_prototypes(amnen, exemplar_rows, replace_existing=False)


def rebuild_goteborg_prototypes(
    amnen: AmnenStore,
    exemplar_rows: Sequence[Mapping],
) -> int:
    """Recompute every Ämne prototype that has Göteborg exemplar embeddings."""
    return _write_prototypes(amnen, exemplar_rows, replace_existing=True)


def _write_prototypes(
    amnen: AmnenStore,
    exemplar_rows: Sequence[Mapping],
    *,
    replace_existing: bool,
) -> int:
    by_label: dict[str, list] = {}
    for row in exemplar_rows:
        label = amne_from_concerns(row.get("concerns"))
        if label is None or not _has_embedding(row):
            continue
        by_label.setdefault(label, []).append(row.get("embedding"))

    updated = 0
    for row in amnen.list_all():
        label = str(row["label"])
        if row.get("prototype") and not replace_existing:
            continue
        prototype = mean_prototype(by_label.get(label, []))
        if prototype is None:
            continue
        amnen.upsert_label(label, prototype=prototype)
        updated += 1
    return updated


def _can_embed_row(row: Mapping) -> bool:
    if is_goteborg_municipality(row.get("municipality_safe_name")):
        return True
    return bool(str(row.get("classification_summary") or "").strip())


def run_embed_classify(
    proposals: EmbedClassifyProposals,
    amnen: AmnenStore,
    embedder: Embedder,
    *,
    threshold: float = DEFAULT_CLASSIFY_THRESHOLD,
    batch_size: int = DEFAULT_EMBED_BATCH_SIZE,
    exemplar_rows: Optional[Sequence[Mapping]] = None,
    on_progress: Optional[Callable[[int, int, str], None]] = None,
    shadow: bool = False,
    evaluations: Optional[ShadowEvaluations] = None,
    rebuild_prototypes: bool = False,
    queued_rows: Optional[Sequence[Mapping]] = None,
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
    queued = (
        list(queued_rows) if queued_rows is not None else list(proposals.list_needing_embed())
    )
    to_embed: list[Mapping] = []

    for row in queued:
        if not _can_embed_row(row):
            continue
        # Göteborg may reuse an existing vector. Non-Göteborg mixed embeddings
        # are invalid once a classification_summary exists — always re-embed.
        if is_goteborg_municipality(row.get("municipality_safe_name")) and _has_embedding(
            row
        ):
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
                municipality_safe_name=row.get("municipality_safe_name"),
                classification_summary=row.get("classification_summary"),
            )
            for row in batch_rows
        ]
        vectors = _embed_texts(embedder, texts)
        for row, embedding in zip(batch_rows, vectors):
            municipality = str(row["municipality_safe_name"])
            matter_id = str(row["matter_id"])
            # Keep needs_embed true until classify (or GBG concerns skip) finishes
            # so a mid-job failure can retry (ADR 0003).
            if not shadow:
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
    if rebuild_prototypes:
        prototypes_updated = rebuild_goteborg_prototypes(amnen, exemplars)
    else:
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
            if not shadow:
                proposals.patch_matter(municipality, matter_id, {"needs_embed": False})
            classify_done += 1
            report(classify_done, classify_total, "classify")
            continue
        assigned, score = classify_amne_scored(
            row["embedding"], prototypes, threshold=threshold
        )
        if shadow:
            if evaluations is not None:
                evaluations.upsert_evaluation(
                    {
                        "municipality_safe_name": municipality,
                        "matter_id": matter_id,
                        "title": row.get("title"),
                        "current_amne": row.get("amne"),
                        "candidate_amne": assigned,
                        "cosine_score": score,
                        "classification_summary": row.get("classification_summary"),
                        "public_summary": row.get("public_summary"),
                        "summary_status": row.get("summary_status"),
                        "summary_status_reason": row.get("summary_status_reason"),
                        "source_excerpt": _source_excerpt(row),
                    }
                )
        else:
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


def _run_summarize_stage(
    proposals: EmbedClassifyProposals,
    summarizer: Summarizer,
    *,
    shadow: bool = False,
    evaluations: Optional[ShadowEvaluations] = None,
) -> tuple[int, list[dict]]:
    summarized = 0
    shadow_ready: list[dict] = []
    for row in list(proposals.list_needing_summary()):
        municipality = str(row["municipality_safe_name"])
        matter_id = str(row["matter_id"])
        attempts = int(row.get("summary_attempts") or 0)
        if attempts >= MAX_SUMMARY_ATTEMPTS:
            continue
        title = str(row.get("title") or "")
        description = str(row.get("description") or "")
        source_hash = proposal_summary_source_hash(title=title, description=description)
        try:
            result = summarizer.summarize(title=title, description=description)
        except Exception as exc:
            logger.error(
                "Summary generation failed for %s %s: %s",
                municipality,
                matter_id,
                exc,
            )
            if shadow:
                continue
            attempts += 1
            status = (
                SUMMARY_STATUS_ERROR
                if attempts >= MAX_SUMMARY_ATTEMPTS
                else SUMMARY_STATUS_PENDING
            )
            proposals.patch_matter(
                municipality,
                matter_id,
                {
                    "summary_attempts": attempts,
                    "summary_status": status,
                    "summary_source_hash": source_hash,
                    "summary_version": CURRENT_SUMMARY_VERSION,
                },
            )
            continue

        if not result.can_summarize:
            if shadow:
                if evaluations is not None:
                    evaluations.upsert_evaluation(
                        {
                            "municipality_safe_name": municipality,
                            "matter_id": matter_id,
                            "title": row.get("title"),
                            "current_amne": row.get("amne"),
                            "candidate_amne": None,
                            "cosine_score": None,
                            "classification_summary": None,
                            "public_summary": None,
                            "summary_status": SUMMARY_STATUS_UNSUMMARIZABLE,
                            "summary_status_reason": result.summary_status_reason,
                            "source_excerpt": _source_excerpt(row),
                        }
                    )
                summarized += 1
                continue
            proposals.patch_matter(
                municipality,
                matter_id,
                {
                    "classification_summary": None,
                    "public_summary": None,
                    "summary_status": SUMMARY_STATUS_UNSUMMARIZABLE,
                    "summary_status_reason": result.summary_status_reason,
                    "summary_version": CURRENT_SUMMARY_VERSION,
                    "summary_source_hash": source_hash,
                    "summary_attempts": attempts,
                    "needs_embed": False,
                    "amne": None,
                },
            )
            summarized += 1
            continue

        complete_fields = {
            "classification_summary": result.classification_summary,
            "public_summary": result.public_summary,
            "summary_status": SUMMARY_STATUS_COMPLETE,
            "summary_status_reason": None,
            "summary_version": CURRENT_SUMMARY_VERSION,
            "summary_source_hash": source_hash,
            "summary_attempts": attempts,
            "needs_embed": True,
            "embedding": None,
        }
        if shadow:
            shadow_ready.append({**dict(row), **complete_fields})
        else:
            proposals.patch_matter(municipality, matter_id, complete_fields)
        summarized += 1
    return summarized, shadow_ready


def run_amne_pipeline(
    proposals: EmbedClassifyProposals,
    amnen: AmnenStore,
    embedder: Embedder,
    *,
    summarizer: Summarizer,
    threshold: float = DEFAULT_CLASSIFY_THRESHOLD,
    batch_size: int = DEFAULT_EMBED_BATCH_SIZE,
    exemplar_rows: Optional[Sequence[Mapping]] = None,
    on_progress: Optional[Callable[[int, int, str], None]] = None,
    shadow: bool = False,
    evaluations: Optional[ShadowEvaluations] = None,
) -> EmbedClassifyResult:
    """Summarize non-Göteborg Förslag, then embed and classify. Sync stays independent."""
    summarized, shadow_ready = _run_summarize_stage(
        proposals, summarizer, shadow=shadow, evaluations=evaluations
    )
    result = run_embed_classify(
        proposals,
        amnen,
        embedder,
        threshold=threshold,
        batch_size=batch_size,
        exemplar_rows=exemplar_rows,
        on_progress=on_progress,
        shadow=shadow,
        evaluations=evaluations,
        rebuild_prototypes=True,
        queued_rows=shadow_ready if shadow else None,
    )
    return EmbedClassifyResult(
        embedded=result.embedded,
        classified=result.classified,
        prototypes_updated=result.prototypes_updated,
        summarized=summarized,
    )


def _source_excerpt(row: Mapping, limit: int = 280) -> str:
    text = " ".join(str(row.get("description") or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."

