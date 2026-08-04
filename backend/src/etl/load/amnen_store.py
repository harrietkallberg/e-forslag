"""Supabase adapter for the national Ämnen vocabulary table."""

from __future__ import annotations

from typing import Optional, Sequence



class SupabaseAmnenStore:
    def __init__(self, supabase):
        self._supabase = supabase

    def list_all(self) -> list[dict]:
        resp = self._supabase.table("amnen").select("label,prototype,created_at").execute()
        return list(resp.data or [])

    def list_labels(self) -> list[str]:
        return sorted(str(row["label"]) for row in self.list_all() if row.get("label"))

    def upsert_label(self, label: str, *, prototype: Optional[Sequence[float]] = None) -> None:
        payload: dict = {"label": label}
        if prototype is not None:
            payload["prototype"] = list(prototype)
        self._supabase.table("amnen").upsert(payload, on_conflict="label").execute()
