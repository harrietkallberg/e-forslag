from typing import Callable, Mapping, Optional, Sequence

from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME, is_goteborg_municipality


# PostgREST/Supabase default max rows; page explicitly so catalogs >1000 work.
_SUPABASE_PAGE_SIZE = 1000


def embedding_is_non_empty(embedding: object) -> bool:
    if embedding is None:
        return False
    if isinstance(embedding, Sequence) and not isinstance(embedding, (str, bytes)):
        return len(embedding) > 0
    return bool(embedding)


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
        return _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "matter_id,voting_active,rostlank,progress_num,"
                    "standardized_decision,raw_decision,files"
                )
                .eq("municipality_safe_name", municipality_safe_name)
            )
        )

    def list_amne_sync_state(self, municipality_safe_name: str) -> list[dict]:
        """Fields needed to prepare Ämne/content-hash on sync without transferring embeddings."""
        return _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "matter_id,content_hash,has_embedding,needs_embed,concerns,amne,"
                    "summary_status,summary_version,summary_source_hash,summary_attempts,"
                    "description,summary,files"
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
                    "concerns,amne,needs_embed,classification_summary,public_summary,"
                    "summary_status,summary_status_reason"
                )
                .eq("needs_embed", True)
                .is_("embedding", "null")
            )
        )
        needing_classify = _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "municipality_safe_name,matter_id,concerns,amne,needs_embed,"
                    "embedding,classification_summary,public_summary,summary_status,"
                    "summary_status_reason,title,summary,description"
                )
                .eq("needs_embed", True)
                .not_.is_("embedding", "null")
            )
        )
        return list(needing_text) + list(needing_classify)

    def list_needing_summary(self) -> list[dict]:
        return _supabase_fetch_all(
            lambda: (
                self._supabase.table("proposals")
                .select(
                    "municipality_safe_name,matter_id,title,description,summary,"
                    "amne,summary_status,summary_attempts,summary_version,"
                    "summary_source_hash,classification_summary,public_summary,"
                    "summary_status_reason"
                )
                .eq("summary_status", "pending")
                .neq("municipality_safe_name", GBG_MUNICIPALITY_SAFE_NAME)
            )
        )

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
        """Fields needed to prepare Ämne/content-hash on sync without transferring embeddings."""
        return [
            {
                "matter_id": row.get("matter_id"),
                "content_hash": row.get("content_hash"),
                "needs_embed": row.get("needs_embed"),
                "concerns": row.get("concerns"),
                "amne": row.get("amne"),
                "has_embedding": embedding_is_non_empty(row.get("embedding")),
                "summary_status": row.get("summary_status"),
                "summary_version": row.get("summary_version"),
                "summary_source_hash": row.get("summary_source_hash"),
                "summary_attempts": row.get("summary_attempts"),
                "description": row.get("description"),
                "summary": row.get("summary"),
                "files": row.get("files"),
            }
            for row in self.list_by_municipality(municipality_safe_name)
        ]

    def list_needing_embed(self) -> list[dict]:
        return [dict(row) for row in self._rows.values() if row.get("needs_embed")]

    def list_needing_summary(self) -> list[dict]:
        return [
            dict(row)
            for row in self._rows.values()
            if not is_goteborg_municipality(row.get("municipality_safe_name"))
            and row.get("summary_status") == "pending"
        ]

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
