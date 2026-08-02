"""Plan post-sync patches so leftovers leave Aktivt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Mapping, Sequence

from src.rostlank import attach_rostlank

ORPHAN_STAMP_FIELDS = {
    "progress_num": 4,
    "standardized_decision": "Avslag",
    "raw_decision": "Ej längre listad",
}


@dataclass(frozen=True)
class ReconcilePlan:
    deactivate_matter_ids: frozenset[str]
    orphan_stamp_matter_ids: frozenset[str]
    orphan_stamp_fields: Mapping[str, object]
    rostlank_by_matter_id: Mapping[str, str]


def plan_reconcile(
    *,
    existing_rows: Sequence[Mapping],
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    orphan_stamp_allowed: bool,
) -> ReconcilePlan:
    existing_ids = {
        str(row["matter_id"]) for row in existing_rows if row.get("matter_id") is not None
    }
    active = set(active_matter_ids)
    archived = set(archived_matter_ids)
    deactivate = frozenset(existing_ids - active)
    orphans = frozenset()
    if orphan_stamp_allowed:
        orphans = frozenset(existing_ids - active - archived)

    rostlank_backfill: dict[str, str] = {}
    for row in existing_rows:
        matter_id = row.get("matter_id")
        if matter_id is None:
            continue
        matter_id = str(matter_id)
        if row.get("rostlank"):
            continue
        link = attach_rostlank({"matter_id": matter_id, "base_url": row.get("base_url")})
        if link:
            rostlank_backfill[matter_id] = link

    return ReconcilePlan(
        deactivate_matter_ids=deactivate,
        orphan_stamp_matter_ids=orphans,
        orphan_stamp_fields=dict(ORPHAN_STAMP_FIELDS),
        rostlank_by_matter_id=rostlank_backfill,
    )
