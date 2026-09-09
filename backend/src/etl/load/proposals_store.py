"""Proposals adapters, over the ADR 0008 ownership split.

One Förslag now lives in two tables: source-owned and ingest-owned columns on
`proposals`, everything Mitt Förslag derives on `proposal_enrichment`. Callers
above this seam still see one flat row, exactly as they did when PostgREST
served one table — the adapter is what routes each field to its owner.

`standardized_decision` is not a column on either (ADR 0009). Reads resolve it
with `etl.transform.decision_mapping.resolve_standardized_decision`, in the
same order `proposals_public` uses; writes drop it.
"""

from typing import Mapping, Optional, Sequence

from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME, is_goteborg_municipality
from etl.transform.decision_mapping import resolve_standardized_decision

# Source-owned and ingest-owned columns the sync may write (ADR 0008). `id` and
# `updated_at` are the database's: a default and a trigger.
PROPOSAL_COLUMNS: frozenset[str] = frozenset(
    {
        "municipality_safe_name",
        "matter_id",
        "title",
        "description",
        "summary",
        "concerns",
        "send_to",
        "end_date",
        "votes",
        "raw_decision",
        "voting_active",
        "files",
        "rostlank",
    }
)

# Ingest-owned (ADR 0008): constructed at aggregation time, written once on
# insert and never rewritten, so a Kommun editing base_url cannot rewrite the
# vote links of Förslag aggregated years earlier.
INGEST_OWNED_COLUMNS: frozenset[str] = frozenset({"rostlank"})

# Derived (ADR 0008): a full re-ingest must not be able to damage these, which
# is why they are a separate table rather than a convention.
ENRICHMENT_COLUMNS: frozenset[str] = frozenset(
    {
        "amne",
        "content_hash",
        "embedding",
        "needs_embed",
        "classification_summary",
        "public_summary",
        "summary_version",
        "summary_source_hash",
        "summary_status",
        "summary_attempts",
        "summary_status_reason",
        "last_seen_in_active_feed_at",
        "delisted_at",
    }
)

# Computed in flight by apply_standardized_decision so the sync can decide
# whether to keep Bifogade filer, then dropped here: Status is a join now.
DERIVED_ON_READ: frozenset[str] = frozenset({"standardized_decision"})

KEY_COLUMNS = ("municipality_safe_name", "matter_id")


def embedding_is_non_empty(embedding: object) -> bool:
    if embedding is None:
        return False
    if isinstance(embedding, Sequence) and not isinstance(embedding, (str, bytes)):
        return len(embedding) > 0
    return bool(embedding)


def split_fields(fields: Mapping) -> tuple[dict, dict]:
    """Route a flat row to (`proposals` columns, `proposal_enrichment` columns).

    Raises on a field that belongs to neither. PostgREST answered an unknown
    column with a 400; silently dropping one here would turn a typo into data
    that quietly never gets written.
    """
    source: dict = {}
    enrichment: dict = {}
    unknown: list[str] = []
    for name, value in fields.items():
        if name in DERIVED_ON_READ:
            continue
        if name in PROPOSAL_COLUMNS:
            source[name] = value
        elif name in ENRICHMENT_COLUMNS:
            enrichment[name] = value
        else:
            unknown.append(name)
    if unknown:
        raise ValueError(
            "No column owns "
            + ", ".join(sorted(unknown))
            + ". Source-owned columns live on proposals, derived ones on "
            "proposal_enrichment (ADR 0008)."
        )
    return source, enrichment


def _jsonb(row: dict) -> dict:
    """`files` is jsonb; psycopg needs it wrapped, not handed a bare list."""
    if "files" in row and row["files"] is not None:
        from psycopg.types.json import Json

        return {**row, "files": Json(row["files"])}
    return row


def _upsert_sql(table: str, columns: Sequence[str], *, keep_existing: Sequence[str] = ()) -> str:
    updatable = [c for c in columns if c not in KEY_COLUMNS]
    placeholders = ", ".join(f"%({c})s" for c in columns)
    assignments = ", ".join(
        f"{c} = COALESCE({table}.{c}, EXCLUDED.{c})" if c in keep_existing else f"{c} = EXCLUDED.{c}"
        for c in updatable
    )
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(KEY_COLUMNS)}) DO "
    )
    return sql + (f"UPDATE SET {assignments}" if updatable else "NOTHING")


# Every read joins the same three tables: the Förslag, what we derived about
# it, and the Kommun's mapping for its raw label. The mapping column is named
# `mapped_decision` so it cannot be mistaken for a stored Status.
_FROM_PROPOSALS = """
  FROM proposals p
  LEFT JOIN proposal_enrichment e
    ON e.municipality_safe_name = p.municipality_safe_name
   AND e.matter_id = p.matter_id
  LEFT JOIN decision_mappings m
    ON m.municipality_safe_name = p.municipality_safe_name
   AND m.raw_decision = p.raw_decision
"""


def _with_status(row: dict) -> dict:
    """Replace the raw mapping join with the resolved Status."""
    mapped = row.pop("mapped_decision", None)
    row["standardized_decision"] = resolve_standardized_decision(row, mapped)
    return row


class NeonProposalsStore:
    """Proposals adapter backed by a psycopg connection to Neon."""

    def __init__(self, conn):
        self._conn = conn

    def _fetch(self, sql: str, params: Sequence = ()) -> list[dict]:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        source_rows: list[dict] = []
        enrichment_rows: list[dict] = []
        for row in rows:
            source, enrichment = split_fields(row)
            source["municipality_safe_name"] = municipality_safe_name
            source["matter_id"] = str(source["matter_id"])
            source_rows.append(_jsonb(source))
            if enrichment:
                enrichment.update(
                    municipality_safe_name=municipality_safe_name,
                    matter_id=source["matter_id"],
                )
                enrichment_rows.append(enrichment)
        if not source_rows:
            return 0

        with self._conn.cursor() as cur:
            self._executemany(cur, "proposals", source_rows, keep_existing=INGEST_OWNED_COLUMNS)
            self._executemany(cur, "proposal_enrichment", enrichment_rows)
        return len(source_rows)

    @staticmethod
    def _executemany(cur, table: str, rows: Sequence[Mapping], *, keep_existing=()) -> None:
        """One statement per distinct column set.

        `sync_municipality_direct` already groups rows by their keys before
        calling us, because a partial detail fetch legitimately produces rows
        with fewer columns and an absent column must not be written as NULL.
        Grouping again here keeps that guarantee inside the adapter.
        """
        by_columns: dict[tuple[str, ...], list[Mapping]] = {}
        for row in rows:
            by_columns.setdefault(tuple(sorted(row.keys())), []).append(row)
        for columns, batch in by_columns.items():
            cur.executemany(_upsert_sql(table, columns, keep_existing=keep_existing), batch)

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]:
        rows = self._fetch(
            "SELECT p.matter_id, p.voting_active, p.rostlank, p.raw_decision, p.files,"
            " e.delisted_at, m.standardized_decision AS mapped_decision"
            + _FROM_PROPOSALS
            + " WHERE p.municipality_safe_name = %s",
            (municipality_safe_name,),
        )
        return [_with_status(row) for row in rows]

    def list_amne_sync_state(self, municipality_safe_name: str) -> list[dict]:
        """Fields needed to prepare Ämne/content-hash on sync without transferring embeddings."""
        return self._fetch(
            "SELECT p.matter_id, e.content_hash, e.needs_embed, p.concerns, e.amne,"
            " (e.embedding IS NOT NULL AND cardinality(e.embedding) > 0) AS has_embedding,"
            " e.summary_status, e.summary_version, e.summary_source_hash, e.summary_attempts,"
            " p.description, p.summary, p.files"
            + _FROM_PROPOSALS
            + " WHERE p.municipality_safe_name = %s",
            (municipality_safe_name,),
        )

    def list_needing_embed(self) -> list[dict]:
        # Split so we do not pull 1536-d vectors for rows that still need text,
        # nor title/summary/description for rows that only need classify.
        common = (
            "p.municipality_safe_name, p.matter_id, p.title, p.summary, p.description,"
            " p.concerns, e.amne, e.needs_embed, e.classification_summary, e.public_summary,"
            " e.summary_status, e.summary_status_reason"
        )
        needing_text = self._fetch(
            f"SELECT {common}"
            + _FROM_PROPOSALS
            + " WHERE e.needs_embed AND e.embedding IS NULL"
        )
        needing_classify = self._fetch(
            f"SELECT {common}, e.embedding"
            + _FROM_PROPOSALS
            + " WHERE e.needs_embed AND e.embedding IS NOT NULL"
        )
        return needing_text + needing_classify

    def list_needing_summary(self) -> list[dict]:
        return self._fetch(
            "SELECT p.municipality_safe_name, p.matter_id, p.title, p.description, p.summary,"
            " e.amne, e.summary_status, e.summary_attempts, e.summary_version,"
            " e.summary_source_hash, e.classification_summary, e.public_summary,"
            " e.summary_status_reason"
            + _FROM_PROPOSALS
            + " WHERE e.summary_status = 'pending' AND p.municipality_safe_name <> %s",
            (GBG_MUNICIPALITY_SAFE_NAME,),
        )

    def list_gbg_exemplars(
        self, municipality_safe_name: Optional[str] = None
    ) -> list[dict]:
        name = (
            municipality_safe_name
            if municipality_safe_name is not None
            else GBG_MUNICIPALITY_SAFE_NAME
        )
        # The "has concerns and an embedding" filter runs in SQL rather than in
        # Python, so a Kommun's un-embedded rows never cross the wire.
        return self._fetch(
            "SELECT p.matter_id, p.concerns, e.embedding, e.amne"
            + _FROM_PROPOSALS
            + " WHERE p.municipality_safe_name = %s"
            " AND p.concerns IS NOT NULL AND p.concerns <> ''"
            " AND e.embedding IS NOT NULL AND cardinality(e.embedding) > 0",
            (name,),
        )

    def patch_matter(
        self,
        municipality_safe_name: str,
        matter_id: str,
        fields: Mapping[str, object],
    ) -> None:
        source, enrichment = split_fields(fields)
        matter_id = str(matter_id)
        with self._conn.cursor() as cur:
            if source:
                assignments = ", ".join(f"{c} = %({c})s" for c in source)
                cur.execute(
                    f"UPDATE proposals SET {assignments}"
                    " WHERE municipality_safe_name = %(municipality_safe_name)s"
                    " AND matter_id = %(matter_id)s",
                    _jsonb(
                        {
                            **source,
                            "municipality_safe_name": municipality_safe_name,
                            "matter_id": matter_id,
                        }
                    ),
                )
            if enrichment:
                # Upsert, not update: enrichment rows are not created by the
                # ingest, and one for a Förslag that is not in `proposals` is
                # inert by design (see the table's comment in the schema).
                enrichment.update(
                    municipality_safe_name=municipality_safe_name, matter_id=matter_id
                )
                cur.execute(
                    _upsert_sql("proposal_enrichment", tuple(enrichment)), enrichment
                )


class MemoryProposalsStore:
    """In-memory proposals adapter for tests.

    Holds one flat dict per Förslag rather than mirroring the two-table split —
    what it has to match is the *shape callers see*, and the only place the
    split shows through is Status, which it resolves with the same function
    NeonProposalsStore uses.
    """

    def __init__(self, seed: Sequence[Mapping] | None = None):
        self._rows: dict[tuple[str, str], dict] = {}
        for row in seed or []:
            key = (str(row["municipality_safe_name"]), str(row["matter_id"]))
            self._rows[key] = dict(row)

    def _resolved(self, row: Mapping) -> dict:
        out = dict(row)
        out["standardized_decision"] = resolve_standardized_decision(
            out, out.get("standardized_decision")
        )
        return out

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        for row in rows:
            split_fields(row)  # same "no column owns this" check the real store makes
            matter_id = str(row["matter_id"])
            key = (municipality_safe_name, matter_id)
            merged = dict(self._rows.get(key) or {})
            merged.update(dict(row))
            merged["municipality_safe_name"] = municipality_safe_name
            merged["matter_id"] = matter_id
            merged.pop("standardized_decision", None)
            self._rows[key] = merged
        return len(rows)

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]:
        return [
            self._resolved(row)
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
        split_fields(fields)
        key = (municipality_safe_name, str(matter_id))
        existing = self._rows.get(key)
        if existing is None:
            return
        existing.update(fields)

    def get(self, municipality_safe_name: str, matter_id: str) -> Optional[dict]:
        row = self._rows.get((municipality_safe_name, str(matter_id)))
        return self._resolved(row) if row is not None else None
