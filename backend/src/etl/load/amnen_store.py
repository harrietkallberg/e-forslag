"""Neon adapter for the national Ämnen vocabulary table."""

from __future__ import annotations

from typing import Mapping, Optional, Sequence


class NeonAmnenStore:
    def __init__(self, conn):
        self._conn = conn

    def list_all(self) -> list[dict]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT label, prototype, created_at FROM amnen")
            return [dict(row) for row in cur.fetchall()]

    def list_labels(self) -> list[str]:
        return sorted(str(row["label"]) for row in self.list_all() if row.get("label"))

    def upsert_label(self, label: str, *, prototype: Optional[Sequence[float]] = None) -> None:
        with self._conn.cursor() as cur:
            if prototype is None:
                # A label with no prototype must not blank an existing one:
                # collect_promotions inserts new Göteborg Gäller labels on every
                # sync, long before the classify job computes their prototype.
                cur.execute(
                    "INSERT INTO amnen (label) VALUES (%s) ON CONFLICT (label) DO NOTHING",
                    (label,),
                )
            else:
                cur.execute(
                    "INSERT INTO amnen (label, prototype) VALUES (%s, %s)"
                    " ON CONFLICT (label) DO UPDATE SET prototype = EXCLUDED.prototype",
                    (label, list(prototype)),
                )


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
