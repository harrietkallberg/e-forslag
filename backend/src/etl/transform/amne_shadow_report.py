"""Format shadow Ämne evaluation rows as a Markdown review artifact."""

from __future__ import annotations

from collections import Counter
from typing import Mapping, Optional, Sequence

BORDERLINE_BAND = 0.05
SUSPICIOUS_HIGH = 0.95


def render_shadow_report(
    rows: Sequence[Mapping],
    *,
    threshold: float,
    borderline_band: float = BORDERLINE_BAND,
) -> str:
    sample = list(rows)
    n = len(sample)
    municipalities = sorted(
        {str(r.get("municipality_safe_name") or "") for r in sample if r.get("municipality_safe_name")}
    )
    equal = [r for r in sample if r.get("candidate_amne") == r.get("current_amne")]
    differ = [
        r
        for r in sample
        if r.get("summary_status") != "unsummarizable"
        and r.get("candidate_amne") != r.get("current_amne")
    ]
    candidate_null = [r for r in sample if r.get("candidate_amne") is None]
    unsum = [r for r in sample if r.get("summary_status") == "unsummarizable"]
    reason_counts = Counter(
        str(r.get("summary_status_reason") or "unknown") for r in unsum
    )
    amne_counts = Counter(
        str(r.get("candidate_amne") or "(null)") for r in sample
    )
    scores = [
        float(r["cosine_score"])
        for r in sample
        if r.get("cosine_score") is not None
    ]

    lines = [
        "# Shadow Ämne review",
        "",
        "Judge **summary quality** and **classifier quality** separately. A good Ämne assignment does not mean the public summary is faithful, and vice versa.",
        "",
        "## Summary",
        "",
        f"- Sample size: **{n}**",
        f"- Municipality coverage: {', '.join(municipalities) or '(none)'} ({len(municipalities)})",
        f"- Candidate Ämne equals current: {_count_pct(len(equal), n)}",
        f"- Candidate Ämne differs: {_count_pct(len(differ), n)}",
        f"- Candidate Ämne is null: {_count_pct(len(candidate_null), n)}",
        f"- Unsummarizable: {_count_pct(len(unsum), n)}",
    ]
    if reason_counts:
        lines.append("- Unsummarizable by reason:")
        for reason, count in sorted(reason_counts.items()):
            lines.append(f"  - `{reason}`: {_count_pct(count, n)}")
    lines.append("- Candidate Ämne distribution:")
    for label, count in amne_counts.most_common():
        lines.append(f"  - {label}: {_count_pct(count, n)}")
    lines.extend(_score_summary(scores, threshold, borderline_band))
    lines.extend(
        [
            "",
            "## Representative sample",
            "",
            _main_table(_representative(sample)),
            "",
            "## Changed classifications",
            "",
            _detail_section(differ, include_excerpt=True),
            "",
            "## Borderline scores",
            "",
            _detail_section(
                _borderline(sample, threshold, borderline_band),
                include_excerpt=True,
            ),
            "",
            "## Unsummarizable cases",
            "",
            _detail_section(unsum, include_excerpt=True),
            "",
            "## Potentially suspicious cases",
            "",
            _detail_section(_suspicious(sample, threshold), include_excerpt=True),
        ]
    )
    return "\n".join(lines) + "\n"


def _count_pct(count: int, n: int) -> str:
    if n <= 0:
        return f"{count} (n/a)"
    return f"{count} ({100.0 * count / n:.0f}%)"


def _score_summary(scores: Sequence[float], threshold: float, band: float) -> list[str]:
    if not scores:
        return ["- Cosine scores: none"]
    ordered = sorted(scores)
    mid = ordered[len(ordered) // 2]
    low = threshold - band
    high = threshold + band
    borderline = sum(1 for s in scores if low <= s <= high)
    return [
        f"- Cosine scores: n={len(scores)}, min={ordered[0]:.3f}, median={mid:.3f}, max={ordered[-1]:.3f}",
        f"- Borderline band around {threshold:.2f} (±{band:.2f}): {borderline}",
    ]


def _representative(rows: Sequence[Mapping], limit: int = 12) -> list[Mapping]:
    by_mun: dict[str, list[Mapping]] = {}
    for row in rows:
        by_mun.setdefault(str(row.get("municipality_safe_name") or ""), []).append(row)
    picked: list[Mapping] = []
    while len(picked) < limit and any(by_mun.values()):
        for mun in sorted(by_mun):
            if by_mun[mun] and len(picked) < limit:
                picked.append(by_mun[mun].pop(0))
    return picked


def _borderline(
    rows: Sequence[Mapping], threshold: float, band: float
) -> list[Mapping]:
    low, high = threshold - band, threshold + band
    return [
        r
        for r in rows
        if r.get("cosine_score") is not None and low <= float(r["cosine_score"]) <= high
    ]


def _suspicious(rows: Sequence[Mapping], threshold: float) -> list[Mapping]:
    flagged = []
    for row in rows:
        score = row.get("cosine_score")
        if score is None:
            continue
        value = float(score)
        if value >= SUSPICIOUS_HIGH:
            flagged.append(row)
        elif row.get("candidate_amne") and value <= threshold + 0.02:
            flagged.append(row)
    return flagged


def _main_table(rows: Sequence[Mapping]) -> str:
    if not rows:
        return "_None._"
    header = (
        "| Kommun | matter_id | title | current Ämne | candidate Ämne | cosine | "
        "classification_summary | public_summary | status |"
    )
    sep = "|---|---|---|---|---|---|---|---|---|"
    body = [header, sep]
    for row in rows:
        body.append(
            "| "
            + " | ".join(
                [
                    _cell(row.get("municipality_safe_name")),
                    _cell(row.get("matter_id")),
                    _cell(row.get("title")),
                    _cell(row.get("current_amne"), empty="(null)"),
                    _cell(row.get("candidate_amne"), empty="(null)"),
                    _score_cell(row.get("cosine_score")),
                    _cell(row.get("classification_summary")),
                    _cell(row.get("public_summary")),
                    _status_cell(row),
                ]
            )
            + " |"
        )
    return "\n".join(body)


def _detail_section(rows: Sequence[Mapping], *, include_excerpt: bool) -> str:
    if not rows:
        return "_None._"
    chunks = [_main_table(rows)]
    if include_excerpt:
        chunks.append("")
        for row in rows:
            excerpt = _excerpt(row.get("description") or row.get("source_excerpt"))
            chunks.append(
                f"### {row.get('municipality_safe_name')} / {row.get('matter_id')}"
            )
            chunks.append("")
            chunks.append(f"- Title: {row.get('title')}")
            chunks.append(f"- Current production Ämne: {row.get('current_amne')}")
            chunks.append(f"- Candidate Ämne: {row.get('candidate_amne')}")
            chunks.append(
                f"- classification_summary: {row.get('classification_summary')}"
            )
            chunks.append(f"- public_summary: {row.get('public_summary')}")
            if excerpt:
                chunks.append(f"- Source excerpt: {excerpt}")
            chunks.append("")
    return "\n".join(chunks).rstrip()


def _cell(value: object, *, empty: str = "") -> str:
    text = "" if value is None else str(value)
    text = text.replace("|", "/").replace("\n", " ").strip()
    if not text:
        return empty
    if len(text) > 80:
        return text[:77] + "..."
    return text


def _score_cell(value: object) -> str:
    if value is None:
        return ""
    return f"{float(value):.3f}"


def _status_cell(row: Mapping) -> str:
    status = str(row.get("summary_status") or "")
    reason = row.get("summary_status_reason")
    if reason:
        return f"{status}/{reason}"
    return status


def _excerpt(text: Optional[object], limit: int = 280) -> str:
    if not text:
        return ""
    compact = " ".join(str(text).split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."
