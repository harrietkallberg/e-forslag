"""Plan and apply post-sync patches so leftovers leave Aktivt.

Four determinations, all of them about a Förslag's *presence in the feeds*
rather than about anything the Kommun said:

  deactivate   not in this run's active feed, so it cannot stay Aktivt (0002).
  last seen    in the active feed, so stamp `last_seen_in_active_feed_at` —
               the evidence behind every later delisting.
  delist       in neither feed nor this run's payload, and its leftover Status
               was empty or Röstning pågår (0002 as amended by 0008).
  relist       delisted, and back in a feed. Only positive evidence clears the
               determination, because nothing else can.

The middle two read a *resolved* Status off the row, which is why the store
hands one over (`resolve_standardized_decision`) rather than leaving reconcile
to join `decision_mappings` itself.

**Two vocabularies, on purpose.** `orphan` names the *input* condition — a
Förslag in neither feed nor this run's payload — and `delist` names the
*determination* made about one, which since ADR 0008 is a timestamp rather than
a stamped string. They are not synonyms: every delisting starts from an orphan,
but an orphan whose leftover Status is already Avslutat, or unreadable, is not
delisted. `orphan_stamp_allowed` keeps its older name for a harder reason: it
is a field on the admin-sync HTTP body that `api/lib/adminSync.js` reads, so
renaming it means a coordinated Node and Python change with a version-skew
window in between, for no behavioural gain.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import AbstractSet, Mapping, MutableMapping, Optional, Protocol, Sequence

from etl.transform.decision_mapping import orphan_patch_for_row
from etl.transform.normalize import attach_rostlank


class ProposalsStore(Protocol):
    """Structural type for the proposals adapter this module depends on.

    Matches both NeonProposalsStore and MemoryProposalsStore in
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
    relist_matter_ids: frozenset[str] = frozenset()
    # Every Förslag this run found in the active feed, and the moment it was
    # found. One timestamp for the whole Kommun, shared with any delisting the
    # same plan makes, so the audit trail reads as one observation rather than
    # as a scatter of microseconds.
    last_seen_matter_ids: frozenset[str] = frozenset()
    last_seen_at: Optional[datetime] = None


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
    now: Optional[datetime] = None,
) -> ReconcilePlan:
    now = now or datetime.now(timezone.utc)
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
        patch = orphan_patch_for_row(existing_by_id[matter_id], now=now)
        if patch:
            orphan_patches[matter_id] = patch

    # A Förslag the Kommun lists again is not delisted. Under the old shape this
    # needed no rule: the sentinel lived in `standardized_decision`, and the next
    # upsert of a re-listed row simply overwrote it. Delisting is a timestamp in
    # enrichment now (ADR 0008) and the upsert never touches it, so without this
    # a Förslag that comes back would stay hidden for good — proposals_public
    # resolves `delisted_at` before anything else.
    #
    # Only positive evidence relists: appearing in the active feed, the archived
    # feed, or this run's payload. A failed archived fetch narrows that set
    # rather than widening it, so it can never republish by accident.
    #
    # `delisted_at` is therefore maintained, not written once — see the column's
    # comment in backend/migrations/neon/0001_initial_schema.sql, which records
    # both halves of the rule.
    listed_again = active | archived
    relist = frozenset(
        matter_id
        for matter_id in existing_by_id.keys() & listed_again
        if existing_by_id[matter_id].get("delisted_at")
    )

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

    # `last_seen_in_active_feed_at` is the evidence behind a delisting: the last
    # moment we can show the Kommun still listed the Förslag. Phase 0 created
    # the column and the data migration deliberately left it NULL, so every
    # value in it from here on was observed by this line.
    last_seen = frozenset(existing_by_id.keys() & active)

    return ReconcilePlan(
        deactivate_matter_ids=deactivate,
        orphan_stamp_matter_ids=orphans,
        orphan_patches_by_matter_id=orphan_patches,
        rostlank_by_matter_id=rostlank_backfill,
        relist_matter_ids=relist,
        last_seen_matter_ids=last_seen,
        last_seen_at=now,
    )


def reconcile_municipality(
    proposals: ProposalsStore,
    *,
    municipality_safe_name: str,
    active_matter_ids: AbstractSet[str],
    archived_matter_ids: AbstractSet[str],
    payload_matter_ids: AbstractSet[str] | None = None,
    orphan_stamp_allowed: bool,
    base_url: Optional[str] = None,
    now: Optional[datetime] = None,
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
        now=now,
    )

    patches: MutableMapping[str, dict] = {}
    for matter_id in plan.deactivate_matter_ids:
        patches.setdefault(matter_id, {})["voting_active"] = False
    for matter_id in plan.last_seen_matter_ids:
        patches.setdefault(matter_id, {})["last_seen_in_active_feed_at"] = plan.last_seen_at
    for matter_id in plan.relist_matter_ids:
        patches.setdefault(matter_id, {})["delisted_at"] = None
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
    base_url: Optional[str] = None,
    now: Optional[datetime] = None,
) -> ReconcilePlan:
    """Upsert then reconcile leftovers on the direct database write path."""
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
        base_url=base_url,
        now=now,
    )
