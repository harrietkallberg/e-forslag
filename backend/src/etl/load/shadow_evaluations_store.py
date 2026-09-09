"""Shadow Ämne evaluation table — separate from production amne."""

from __future__ import annotations

from typing import Mapping, Sequence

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
        payload = {k: v for k, v in dict(row).items() if k in SHADOW_COLUMNS}
        unknown = sorted(set(row) - SHADOW_COLUMNS)
        if unknown:
            raise ValueError(
                "amne_shadow_evaluations has no column " + ", ".join(unknown)
            )
        columns = tuple(payload)
        updatable = [c for c in columns if c not in ("municipality_safe_name", "matter_id")]
        assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in updatable)
        sql = (
            f"INSERT INTO amne_shadow_evaluations ({', '.join(columns)})"
            f" VALUES ({', '.join('%(' + c + ')s' for c in columns)})"
            " ON CONFLICT (municipality_safe_name, matter_id) DO "
        ) + (f"UPDATE SET {assignments}" if updatable else "NOTHING")
        with self._conn.cursor() as cur:
            cur.execute(sql, payload)

    def list_all(self) -> list[dict]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT * FROM amne_shadow_evaluations")
            return [dict(row) for row in cur.fetchall()]
