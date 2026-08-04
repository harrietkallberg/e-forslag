
from typing import Callable, Mapping, Optional, Sequence
 
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME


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
