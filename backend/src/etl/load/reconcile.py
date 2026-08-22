"""Plan and apply post-sync patches so leftovers leave Aktivt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Mapping, MutableMapping, Optional, Protocol, Sequence

from etl.transform.decision_mapping import orphan_patch_for_row
from etl.transform.normalize import attach_rostlank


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
    orphan_patches_by_matter_id: Mapping[str, Mapping[str, object]]
    rostlank_by_matter_id: Mapping[str, str]


def _archived_matter_ids(
    *,
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    payload_matter_ids: AbstractSet[str],
) -> set[str]:
    active = set(active_matter_ids)
    return (set(archived_matter_ids) | set(payload_matter_ids)) - active


def plan_reconcile(
    *,
    existing_rows: Sequence[Mapping],
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    payload_matter_ids: AbstractSet[str] | None = None,
    orphan_stamp_allowed: bool,
    orphan_fallback: Mapping[str, object],
) -> ReconcilePlan:
    existing_by_id = {
        str(row["matter_id"]): row
        for row in existing_rows
        if row.get("matter_id") is not None
    }
    active = set(active_matter_ids)
    archived = _archived_matter_ids(
        active_matter_ids=active_matter_ids,
        archived_matter_ids=archived_matter_ids,
        payload_matter_ids=payload_matter_ids or set(),
    )
    deactivate = frozenset(existing_by_id.keys() - active)
    orphans = frozenset()
    if orphan_stamp_allowed:
        orphans = frozenset(existing_by_id.keys() - active - archived)

    orphan_patches: dict[str, dict] = {}
    for matter_id in orphans:
        patch = orphan_patch_for_row(existing_by_id[matter_id], orphan_fallback)
        if patch:
            orphan_patches[matter_id] = patch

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
        orphan_patches_by_matter_id=orphan_patches,
        rostlank_by_matter_id=rostlank_backfill,
    )


def reconcile_municipality(
    proposals: ProposalsStore,
    *,
    municipality_safe_name: str,
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    payload_matter_ids: AbstractSet[str] | None = None,
    orphan_stamp_allowed: bool,
    orphan_fallback: Mapping[str, object],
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
        payload_matter_ids=payload_matter_ids,
        orphan_stamp_allowed=orphan_stamp_allowed,
        orphan_fallback=orphan_fallback,
    )

    patches: MutableMapping[str, dict] = {}
    for matter_id in plan.deactivate_matter_ids:
        patches.setdefault(matter_id, {})["voting_active"] = False
    for matter_id, orphan_patch in plan.orphan_patches_by_matter_id.items():
        patches.setdefault(matter_id, {}).update(orphan_patch)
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
    orphan_fallback: Mapping[str, object],
    base_url: Optional[str] = None,
) -> ReconcilePlan:
    """Upsert then reconcile leftovers on the direct Supabase write path."""
    if rows:
        rows_by_columns: dict[frozenset[str], list[Mapping]] = {}
        for row in rows:
            rows_by_columns.setdefault(frozenset(row.keys()), []).append(row)
        for compatible_rows in rows_by_columns.values():
            proposals.upsert(municipality_safe_name, compatible_rows)
    payload_matter_ids = {
        str(row["matter_id"]) for row in rows if row.get("matter_id") is not None
    }
    return reconcile_municipality(
        proposals,
        municipality_safe_name=municipality_safe_name,
        active_matter_ids=active_matter_ids,
        archived_matter_ids=archived_matter_ids,
        payload_matter_ids=payload_matter_ids,
        orphan_stamp_allowed=orphan_stamp_allowed,
        orphan_fallback=orphan_fallback,
        base_url=base_url,
    )
