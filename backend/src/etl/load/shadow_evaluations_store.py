"""Shadow Ämne evaluation table — separate from production amne."""

from __future__ import annotations

from typing import Mapping, Sequence


class MemoryShadowEvaluationStore:
    def __init__(self, seed: Sequence[Mapping] | None = None):
        self._rows: dict[tuple[str, str], dict] = {}
        for row in seed or []:
            key = (str(row["municipality_safe_name"]), str(row["matter_id"]))
            self._rows[key] = dict(row)

    def upsert_evaluation(self, row: Mapping) -> None:
        payload = dict(row)
        key = (str(payload["municipality_safe_name"]), str(payload["matter_id"]))
        self._rows[key] = payload

    def list_all(self) -> list[dict]:
        return [dict(row) for row in self._rows.values()]


class SupabaseShadowEvaluationStore:
    def __init__(self, supabase):
        self._supabase = supabase

    def upsert_evaluation(self, row: Mapping) -> None:
        self._supabase.table("amne_shadow_evaluations").upsert(
            dict(row), on_conflict="municipality_safe_name,matter_id"
        ).execute()

    def list_all(self) -> list[dict]:
        resp = (
            self._supabase.table("amne_shadow_evaluations")
            .select("*")
            .execute()
        )
        return list(resp.data or [])
