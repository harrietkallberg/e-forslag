"""Plan and apply post-sync patches so leftovers leave Aktivt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Mapping, MutableMapping, Optional, Protocol, Sequence

from etl.transform.normalize import attach_rostlank

ORPHAN_STAMP_FIELDS = {
    "progress_num": 4,
    "standardized_decision": "Avslag",
    "raw_decision": "Ej längre listad",
}


class ProposalsStore(Protocol):
    """Structural type for the proposals adapter this module depends on.

    Matches both SupabaseProposalsStore and MemoryProposalsStore in
    etl.load.proposals_store — kept here rather than imported from there to
    avoid a load/reconcile <-> load/proposals_store import cycle.
    """

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]: ...

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int: ...

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None: ...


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


def reconcile_municipality(
    proposals: ProposalsStore,
    *,
    municipality_safe_name: str,
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    orphan_stamp_allowed: bool,
    base_url: Optional[str] = None,
) -> ReconcilePlan:
    """Apply left-active reconcile for one Kommun after a successful upsert."""
    existing = [
        {**row, "base_url": row.get("base_url") or base_url}
        for row in proposals.list_by_municipality(municipality_safe_name)
    ]
    plan = plan_reconcile(
        existing_rows=existing,
        active_matter_ids=active_matter_ids,
        archived_matter_ids=archived_matter_ids,
        orphan_stamp_allowed=orphan_stamp_allowed,
    )

    patches: MutableMapping[str, dict] = {}
    for matter_id in plan.deactivate_matter_ids:
        patches.setdefault(matter_id, {})["voting_active"] = False
    for matter_id in plan.orphan_stamp_matter_ids:
        patches.setdefault(matter_id, {}).update(plan.orphan_stamp_fields)
    for matter_id, link in plan.rostlank_by_matter_id.items():
        patches.setdefault(matter_id, {})["rostlank"] = link

    for matter_id, fields in patches.items():
        proposals.patch_matter(municipality_safe_name, matter_id, fields)

    return plan


def sync_municipality_direct(
    proposals: ProposalsStore,
    *,
    municipality_safe_name: str,
    rows: Sequence[Mapping],
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    orphan_stamp_allowed: bool,
    base_url: Optional[str] = None,
) -> ReconcilePlan:
    """Upsert then reconcile leftovers on the direct Supabase write path."""
    if rows:
        proposals.upsert(municipality_safe_name, rows)
    return reconcile_municipality(
        proposals,
        municipality_safe_name=municipality_safe_name,
        active_matter_ids=active_matter_ids,
        archived_matter_ids=archived_matter_ids,
        orphan_stamp_allowed=orphan_stamp_allowed,
        base_url=base_url,
    )