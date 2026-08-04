"""Supabase adapter for the national Ämnen vocabulary table."""

from __future__ import annotations

from typing import Mapping, Optional, Sequence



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

class MemoryAmnenStore:
    """In-memory amnen adapter for tests."""

    def __init__(self, seed: Sequence[Mapping] | None = None):
        self._rows: dict[str, dict] = {}
        for row in seed or []:
            self._rows[str(row["label"])] = dict(row)

    def list_all(self) -> list[dict]:
        return [dict(row) for row in self._rows.values()]

    def list_labels(self) -> list[str]:
        return sorted(self._rows.keys())

    def upsert_label(self, label: str, *, prototype: Optional[Sequence[float]] = None) -> None:
        existing = dict(self._rows.get(label) or {"label": label})
        if prototype is not None:
            existing["prototype"] = list(prototype)
        self._rows[label] = existing

    def get(self, label: str) -> Optional[dict]:
        row = self._rows.get(label)
        return dict(row) if row is not None else None