"""Plan and apply post-sync patches so leftovers leave Aktivt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Callable, Mapping, MutableMapping, Optional, Protocol, Sequence

from src.amne import GBG_MUNICIPALITY_SAFE_NAME
from src.rostlank import attach_rostlank

ORPHAN_STAMP_FIELDS = {
    "progress_num": 4,
    "standardized_decision": "Avslag",
    "raw_decision": "Ej längre listad",
}

# PostgREST/Supabase default max rows; page explicitly so catalogs >1000 work.
_SUPABASE_PAGE_SIZE = 1000


def _supabase_fetch_all(
    build_query: Callable,
    *,
    page_size: int = _SUPABASE_PAGE_SIZE,
) -> list[dict]:
    """Execute a Supabase query builder in pages until a short page."""
    rows: list[dict] = []
    start = 0
    while True:
        resp = build_query().range(start, start + page_size - 1).execute()
        batch = list(resp.data or [])
        rows.extend(batch)
        if len(batch) < page_size:
            break
        start += page_size
    return rows


@dataclass(frozen=True)
class ReconcilePlan:
    deactivate_matter_ids: frozenset[str]
    orphan_stamp_matter_ids: frozenset[str]
    orphan_stamp_fields: Mapping[str, object]
    rostlank_by_matter_id: Mapping[str, str]


class ProposalsStore(Protocol):
    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int: ...

    def list_by_municipality(self, municipality_safe_name: str) -> Sequence[Mapping]: ...

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None: ...


class MemoryProposalsStore:
    """In-memory proposals adapter for tests."""

    def __init__(self, seed: Sequence[Mapping] | None = None):
        self._rows: dict[tuple[str, str], dict] = {}
        for row in seed or []:
            key = (str(row["municipality_safe_name"]), str(row["matter_id"]))
            self._rows[key] = dict(row)

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        for row in rows:
            matter_id = str(row["matter_id"])
            key = (municipality_safe_name, matter_id)
            merged = dict(self._rows.get(key) or {})
            merged.update(dict(row))
            merged["municipality_safe_name"] = municipality_safe_name
            merged["matter_id"] = matter_id
            self._rows[key] = merged
        return len(rows)

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]:
        return [
            dict(row)
            for (mun, _), row in self._rows.items()
            if mun == municipality_safe_name
        ]

    def list_amne_sync_state(self, municipality_safe_name: str) -> list[dict]:
        """Fields needed to prepare Ämne/content-hash on sync without clearing embeddings."""
        return [
            {
                "matter_id": row.get("matter_id"),
                "content_hash": row.get("content_hash"),
                "needs_embed": row.get("needs_embed"),
                "concerns": row.get("concerns"),
                "amne": row.get("amne"),
                "embedding": row.get("embedding"),
            }
            for row in self.list_by_municipality(municipality_safe_name)
        ]

    def list_needing_embed(self) -> list[dict]:
        return [dict(row) for row in self._rows.values() if row.get("needs_embed")]

    def list_gbg_exemplars(
        self, municipality_safe_name: Optional[str] = None
    ) -> list[dict]:
        name = (
            municipality_safe_name
            if municipality_safe_name is not None
            else GBG_MUNICIPALITY_SAFE_NAME
        )
        return [
            dict(row)
            for row in self.list_by_municipality(name)
            if row.get("concerns") and row.get("embedding")
        ]

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None:
        key = (municipality_safe_name, str(matter_id))
        existing = self._rows.get(key)
        if existing is None:
            return
        existing.update(fields)

    def get(self, municipality_safe_name: str, matter_id: str) -> Optional[dict]:
        row = self._rows.get((municipality_safe_name, str(matter_id)))
        return dict(row) if row is not None else None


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


class SupabaseProposalsStore:
    """Proposals adapter backed by the Supabase service-role client."""

    def __init__(self, supabase):
        self._supabase = supabase

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        payload = [
            {**dict(row), "municipality_safe_name": municipality_safe_name} for row in rows
        ]
        self._supabase.table("proposals").upsert(
            payload, on_conflict="municipality_safe_name,matter_id"
        ).execute()
        return len(payload)

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]:
        resp = (
            self._supabase.table("proposals")
            .select(
                "matter_id,voting_active,rostlank,progress_num,standardized_decision,raw_decision"
            )
            .eq("municipality_safe_name", municipality_safe_name)
            .execute()
        )
        return list(resp.data or [])

    def list_amne_sync_state(self, municipality_safe_name: str) -> list[dict]:
        """Fields needed to prepare Ämne/content-hash on sync without clearing embeddings."""
        return _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "matter_id,content_hash,embedding,needs_embed,concerns,amne"
                )
                .eq("municipality_safe_name", municipality_safe_name)
            )
        )

    def list_needing_embed(self) -> list[dict]:
        # Split so we do not pull 1536-d vectors for rows that still need text,
        # nor title/summary/description for rows that only need classify.
        needing_text = _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "municipality_safe_name,matter_id,title,summary,description,"
                    "concerns,amne,needs_embed"
                )
                .eq("needs_embed", True)
                .is_("embedding", "null")
            )
        )
        needing_classify = _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "municipality_safe_name,matter_id,concerns,amne,needs_embed,embedding"
                )
                .eq("needs_embed", True)
                .not_.is_("embedding", "null")
            )
        )
        return list(needing_text) + list(needing_classify)

    def list_gbg_exemplars(
        self, municipality_safe_name: Optional[str] = None
    ) -> list[dict]:
        name = (
            municipality_safe_name
            if municipality_safe_name is not None
            else GBG_MUNICIPALITY_SAFE_NAME
        )
        rows = _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select("matter_id,concerns,embedding,amne")
                .eq("municipality_safe_name", name)
            )
        )
        return [
            row for row in rows if row.get("concerns") and row.get("embedding")
        ]

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None:
        (
            self._supabase.table("proposals")
            .update(dict(fields))
            .eq("municipality_safe_name", municipality_safe_name)
            .eq("matter_id", str(matter_id))
            .execute()
        )
