"""Proposals adapters, over the ADR 0008 ownership split.

One Förslag now lives in two tables: source-owned and ingest-owned columns on
`proposals`, everything Mitt Förslag derives on `proposal_enrichment`. Callers
above this seam still see one flat row, exactly as they did when PostgREST
served one table — the adapter is what routes each field to its owner.

`standardized_decision` is not a column on either (ADR 0009). Reads resolve it
with `etl.transform.decision_mapping.resolve_standardized_decision`, in the
same order `proposals_public` uses; writes drop it. `utfall` is resolved the
same way, from the same mapping row (ADR 0015), and is not a column either.
"""

from typing import Mapping, Optional, Sequence

from etl.infra.db import NATURAL_KEY, check_columns, fetch, jsonb, upsert_sql
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME, is_goteborg_municipality
from etl.transform.decision_mapping import resolve_standardized_decision, resolve_utfall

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
# Utfall comes out of the same join (ADR 0015) and is refused as a write the
# same way, so a read row handed back to upsert cannot fail on it.
DERIVED_ON_READ: frozenset[str] = frozenset({"standardized_decision", "utfall"})

# The delisting determination — reconcile's to make, never an upsert's
# (ADR 0002 as amended by 0008). The sync writes what the Kommun published;
# `delisted_at` is not that, it is our conclusion about a Förslag's *absence*,
# and `proposals_public` honours it ahead of every mapping. A stray value
# arriving with a feed row would hide a Förslag that no later operator edit
# could bring back, so the upsert refuses instead of trusting its caller.
# `patch_matter`, which is how reconcile writes, is unaffected.
RECONCILE_ONLY_COLUMNS: frozenset[str] = frozenset(
    {"delisted_at", "last_seen_in_active_feed_at"}
)


def check_upsertable(fields: Mapping) -> None:
    """Raise if a row bound for an upsert carries reconcile's determination."""
    intruders = sorted(set(fields) & RECONCILE_ONLY_COLUMNS)
    if intruders:
        raise ValueError(
            "The sync may not upsert " + ", ".join(intruders) + ": delisting is "
            "reconcile's determination (ADR 0002 as amended by 0008)."
        )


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
    check_columns(
        (name for name in fields if name not in DERIVED_ON_READ),
        PROPOSAL_COLUMNS | ENRICHMENT_COLUMNS,
        table="proposals/proposal_enrichment",
    )
    source = {k: v for k, v in fields.items() if k in PROPOSAL_COLUMNS}
    enrichment = {k: v for k, v in fields.items() if k in ENRICHMENT_COLUMNS}
    return source, enrichment


# Every read composes the Förslag with what we derived about it (ADR 0008).
_FROM_PROPOSALS = """
  FROM proposals p
  LEFT JOIN proposal_enrichment e
    ON e.municipality_safe_name = p.municipality_safe_name
   AND e.matter_id = p.matter_id
"""

# Only the read that resolves Status also needs the Kommun's mapping for the
# raw label. The column is aliased `mapped_decision` so it cannot be mistaken
# for a stored Status, which ADR 0009 removed.
_FROM_PROPOSALS_WITH_MAPPING = (
    _FROM_PROPOSALS
    + """  LEFT JOIN decision_mappings m
    ON m.municipality_safe_name = p.municipality_safe_name
   AND m.raw_decision = p.raw_decision
"""
)


def _with_status_and_utfall(row: dict) -> dict:
    """Replace the raw mapping join with the resolved Status and Utfall."""
    mapped = row.pop("mapped_decision", None)
    mapped_utfall = row.pop("mapped_utfall", None)
    row["standardized_decision"] = resolve_standardized_decision(row, mapped)
    row["utfall"] = resolve_utfall(row, mapped_utfall)
    return row


class NeonProposalsStore:
    """Proposals adapter backed by a psycopg connection to Neon."""

    def __init__(self, conn):
        self._conn = conn

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        source_rows: list[dict] = []
        enrichment_rows: list[dict] = []
        for row in rows:
            check_upsertable(row)
            source, enrichment = split_fields(row)
            source["municipality_safe_name"] = municipality_safe_name
            source["matter_id"] = str(source["matter_id"])
            source_rows.append(jsonb(source, "files"))
            if enrichment:
                enrichment.update(
                    municipality_safe_name=municipality_safe_name,
                    matter_id=source["matter_id"],
                )
                enrichment_rows.append(enrichment)
        if not source_rows:
            return 0

        # One Förslag, two tables, one transaction. A failure between the halves
        # would leave a row split across the ADR 0008 boundary, and since
        # `delisted_at` is a determination `proposals_public` honours outright,
        # a torn write is not benign. `transaction()` opens an explicit block on
        # an autocommit connection and returns to autocommit after it, so the
        # per-Kommun isolation the sync depends on is untouched.
        with self._conn.transaction(), self._conn.cursor() as cur:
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
            cur.executemany(
                upsert_sql(
                    table, columns, conflict=NATURAL_KEY, keep_existing=keep_existing
                ),
                batch,
            )

    def list_by_municipality(self, municipality_safe_name: str) -> list[dict]:
        rows = fetch(self._conn, 
            "SELECT p.matter_id, p.voting_active, p.rostlank, p.raw_decision, p.files,"
            " e.delisted_at, m.standardized_decision AS mapped_decision,"
            " m.utfall AS mapped_utfall"
            + _FROM_PROPOSALS_WITH_MAPPING
            + " WHERE p.municipality_safe_name = %s",
            (municipality_safe_name,),
        )
        return [_with_status_and_utfall(row) for row in rows]

    def list_amne_sync_state(self, municipality_safe_name: str) -> list[dict]:
        """What the sync needs about a Kommun's stored rows, minus the vectors.

        Two questions, one round trip. It has always answered "how do I prepare
        Ämne and the content hash for this row?"; since ADR 0013 it also
        answers "does this Förslag's detail page have to be fetched at all?",
        which is what `title`, `raw_decision`, `end_date` and `voting_active`
        are for. A second query for one decision per row would be a second read
        of exactly these rows.
        """
        return fetch(self._conn,
            "SELECT p.matter_id, e.content_hash, e.needs_embed, p.concerns, e.amne,"
            " (e.embedding IS NOT NULL AND cardinality(e.embedding) > 0) AS has_embedding,"
            " e.summary_status, e.summary_version, e.summary_source_hash, e.summary_attempts,"
            " p.description, p.summary, p.files,"
            " p.title, p.raw_decision, p.end_date, p.voting_active"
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
        needing_text = fetch(self._conn, 
            f"SELECT {common}"
            + _FROM_PROPOSALS
            + " WHERE e.needs_embed AND e.embedding IS NULL"
        )
        needing_classify = fetch(self._conn, 
            f"SELECT {common}, e.embedding"
            + _FROM_PROPOSALS
            + " WHERE e.needs_embed AND e.embedding IS NOT NULL"
        )
        return needing_text + needing_classify

    def list_needing_summary(self) -> list[dict]:
        return fetch(self._conn, 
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
        return fetch(self._conn, 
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
        # Both halves or neither — see the note on `upsert`.
        with self._conn.transaction(), self._conn.cursor() as cur:
            if source:
                assignments = ", ".join(f"{c} = %({c})s" for c in source)
                cur.execute(
                    f"UPDATE proposals SET {assignments}"
                    " WHERE municipality_safe_name = %(municipality_safe_name)s"
                    " AND matter_id = %(matter_id)s",
                    jsonb(
                        {
                            **source,
                            "municipality_safe_name": municipality_safe_name,
                            "matter_id": matter_id,
                        },
                        "files",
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
                    upsert_sql(
                        "proposal_enrichment", tuple(enrichment), conflict=NATURAL_KEY
                    ),
                    enrichment,
                )


class MemoryProposalsStore:
    """In-memory proposals adapter for tests.

    Holds one flat dict per Förslag rather than mirroring the two-table split —
    what it has to match is the *shape callers see*, and the only place the
    split shows through is Status.

    Status is resolved the way `NeonProposalsStore` resolves it: through
    `decision_mappings`, keyed on the Förslag's `raw_decision`. Seed those with
    the `decision_mappings` argument. A `standardized_decision` on a seeded row
    is *dropped*, because it is not a column and a fake that honoured one would
    let tests pass through a path production never takes.
    """

    def __init__(
        self,
        seed: Sequence[Mapping] | None = None,
        decision_mappings: Sequence[Mapping] | None = None,
    ):
        self._rows: dict[tuple[str, str], dict] = {}
        for row in seed or []:
            key = (str(row["municipality_safe_name"]), str(row["matter_id"]))
            stored = dict(row)
            stored.pop("standardized_decision", None)
            self._rows[key] = stored
        self._mappings: dict[tuple[str, str], tuple[str, Optional[str]]] = {
            (str(m["municipality_safe_name"]), str(m["raw_decision"])): (
                m["standardized_decision"],
                m.get("utfall"),
            )
            for m in decision_mappings or []
        }

    def _resolved(self, row: Mapping) -> dict:
        out = dict(row)
        mapped, mapped_utfall = self._mappings.get(
            (str(out.get("municipality_safe_name")), str(out.get("raw_decision"))),
            (None, None),
        )
        out["standardized_decision"] = resolve_standardized_decision(out, mapped)
        out["utfall"] = resolve_utfall(out, mapped_utfall)
        return out

    def upsert(self, municipality_safe_name: str, rows: Sequence[Mapping]) -> int:
        for row in rows:
            check_upsertable(row)  # same refusals the real store makes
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
                # The ADR 0013 detail-skip predicate reads these four.
                "title": row.get("title"),
                "raw_decision": row.get("raw_decision"),
                "end_date": row.get("end_date"),
                "voting_active": row.get("voting_active"),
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
