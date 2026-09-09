"""Shadow Ämne evaluation table — separate from production amne."""

from __future__ import annotations

from typing import Mapping, Sequence

from etl.infra.db import fetch, upsert_sql

SHADOW_COLUMNS: frozenset[str] = frozenset(
    {
        "municipality_safe_name",
        "matter_id",
        "title",
        "current_amne",
        "candidate_amne",
        "cosine_score",
        "classification_summary",
        "public_summary",
        "summary_status",
        "summary_status_reason",
        "source_excerpt",
    }
)

KEY_COLUMNS = ("municipality_safe_name", "matter_id")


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


class NeonShadowEvaluationStore:
    def __init__(self, conn):
        self._conn = conn

    def upsert_evaluation(self, row: Mapping) -> None:
        payload = dict(row)
        unknown = sorted(set(payload) - SHADOW_COLUMNS)
        if unknown:
            raise ValueError(
                "amne_shadow_evaluations has no column " + ", ".join(unknown)
            )
        with self._conn.cursor() as cur:
            cur.execute(
                upsert_sql(
                    "amne_shadow_evaluations", tuple(payload), conflict=KEY_COLUMNS
                ),
                payload,
            )

    def list_all(self) -> list[dict]:
        return fetch(self._conn, "SELECT * FROM amne_shadow_evaluations")
