"""Move the existing corpus from Supabase into the Neon schema.

ADR 0007 is migrate-and-transform, not re-ingest: per-Kommun history depth runs
from 2017 (Göteborg) to 2024 (Gävle, Sundsvall), and until a re-ingest has been
diffed against the migrated data nobody knows whether that reflects when each
Kommun started or how far its archived feed still reaches. Deleting first would
make the answer unrecoverable.

The transform is the ADR 0008 ownership split:

    proposals            source-owned + ingest-owned columns, verbatim
    proposal_enrichment  everything Mitt Förslag derives
    (dropped)            standardized_decision and progress_num — Status is a
                         join now (ADR 0009), so both are computed or gone

Re-runnable: every write is an upsert keyed on the natural key, so an
interrupted run is fixed by running it again. Reads from Supabase are read-only.

Usage:
    python -m migration.supabase_to_neon [--limit N] [--skip-embeddings]
                                        [--report-only] [--database-url URL]
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Iterable, Iterator, Mapping, Sequence

from migration.neon_connection import direct_url, guard_not_production, load_env

# The sentinel ADR 0002 stamps into raw_decision for a true orphan. Under the
# new shape delisting is a timestamp in enrichment, not a string on the Förslag.
ORPHAN_RAW_DECISION = "Ej längre listad"

# Source-owned (ADR 0008): mirrors what the Kommun published. Only the sync
# writes these. `rostlank` is ingest-owned — same table, different rule.
PROPOSAL_COLUMNS: tuple[str, ...] = (
    "id",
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
    "updated_at",
)

# Derived (ADR 0008): everything Mitt Förslag computes.
ENRICHMENT_COLUMNS: tuple[str, ...] = (
    "municipality_safe_name",
    "matter_id",
    "amne",
    "content_hash",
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
)

# Read from Supabase but deliberately not written anywhere.
DROPPED_PROPOSAL_COLUMNS: tuple[str, ...] = (
    "standardized_decision",  # derived on read by proposals_public (ADR 0009)
    "progress_num",           # dropped entirely, not normalised (ADR 0009)
)

MUNICIPALITY_COLUMNS: tuple[str, ...] = (
    "municipality_code",
    "safe_name",
    "proper_name",
    "in_system",
    "active_url",
    "archived_url",
    "base_url",
    "center_x",
    "center_y",
    "coordinates",
    "voting_threshold",
    "voting_threshold_manually_verified",
    "missing_decision_map",
    "last_fetched",
    "created_at",
)

DECISION_MAPPING_COLUMNS: tuple[str, ...] = (
    "id",
    "municipality_safe_name",
    "raw_decision",
    "standardized_decision",
    "created_at",
)

AMNEN_COLUMNS: tuple[str, ...] = ("label", "created_at")

SHADOW_COLUMNS: tuple[str, ...] = (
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
    "created_at",
    "updated_at",
)

EFTERFRAGAN_COLUMNS: tuple[str, ...] = (
    "id",
    "client_token",
    "municipality_safe_name",
    "created_at",
)

NOT_NULL_DEFAULTS: Mapping[str, Any] = {
    "voting_active": False,
    "needs_embed": False,
    "summary_attempts": 0,
    "in_system": False,
    "voting_threshold_manually_verified": False,
    "missing_decision_map": False,
}


# --------------------------------------------------------------------------
# The transform. Pure, so it can be tested without a database at either end.
# --------------------------------------------------------------------------


def _pick(row: Mapping[str, Any], columns: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column in columns:
        value = row.get(column)
        if value is None and column in NOT_NULL_DEFAULTS:
            value = NOT_NULL_DEFAULTS[column]
        out[column] = value
    return out


def delisted_at_for(row: Mapping[str, Any]) -> Any:
    """When this Förslag stopped being listed, or None.

    Supabase has no such timestamp: ADR 0002's reconcile recorded delisting by
    stamping the sentinel `Ej längre listad`, and ADR 0008 replaces that with a
    timestamp in enrichment. So the migration reads the sentinel back out and
    uses the row's `updated_at` — the closest thing to "when we noticed" that
    the old shape preserved.

    **Both columns carry the sentinel, and which one depends on what the row
    already held.** `orphan_patch_for_row` writes it into `raw_decision` only
    when that column is empty, and into `standardized_decision` only when there
    is no leftover Avslutat Status — so a delisted Förslag that arrived with a
    raw label the Kommun published is marked in `standardized_decision` alone.
    Reading only `raw_decision` would migrate those rows with no `delisted_at`,
    and `proposals_public` would republish any whose raw label maps to a visible
    Status — exactly the Förslag reconcile had taken down.

    `raw_decision` itself is migrated verbatim. Rewriting a source-owned column
    is the sync's business, and whether to stop writing the sentinel at all is
    Phase 2's call.
    """
    for column in ("raw_decision", "standardized_decision"):
        if (row.get(column) or "").strip() == ORPHAN_RAW_DECISION:
            return row.get("updated_at")
    return None


def split_proposal(row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split one Supabase `proposals` row into its source and derived halves.

    Returns (proposals row, proposal_enrichment row). The embedding is carried
    separately — see `embedding_row` — so the bulk pass never has to hold 1536
    doubles per Förslag in memory alongside everything else.
    """
    source = _pick(row, PROPOSAL_COLUMNS)
    enrichment = _pick(row, ENRICHMENT_COLUMNS)
    enrichment["delisted_at"] = delisted_at_for(row)
    return source, enrichment


def embedding_row(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """The enrichment key plus its embedding, or None when there is none.

    Every component is coerced to float: JSON decodes an exact `0` as an int,
    and a list mixing ints and floats has no single Postgres array type.
    """
    embedding = row.get("embedding")
    if not embedding:
        return None
    return {
        "municipality_safe_name": row.get("municipality_safe_name"),
        "matter_id": row.get("matter_id"),
        "embedding": [float(value) for value in embedding],
    }


# --------------------------------------------------------------------------
# SQL
# --------------------------------------------------------------------------


def upsert_sql(table: str, columns: Sequence[str], conflict: Sequence[str]) -> str:
    """An idempotent INSERT ... ON CONFLICT DO UPDATE over `columns`."""
    updatable = [c for c in columns if c not in conflict]
    placeholders = ", ".join(f"%({c})s" for c in columns)
    assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in updatable)
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(conflict)}) DO "
    )
    return sql + (f"UPDATE SET {assignments}" if updatable else "NOTHING")


# --------------------------------------------------------------------------
# Supabase reads (read-only)
# --------------------------------------------------------------------------

# PostgREST caps a response at 1000 rows. Embeddings page far smaller:
# 1536 doubles per Förslag is megabytes of JSON per page.
SUPABASE_PAGE_SIZE = 1000
EMBEDDING_PAGE_SIZE = 100


def _session():
    import requests

    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    url = os.environ.get("SUPABASE_URL")
    if not key or not url:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set; they live "
            "in the gitignored backend/.env.local."
        )
    session = requests.Session()
    session.headers.update({"apikey": key, "Authorization": f"Bearer {key}"})
    return session, url.rstrip("/")


# PostgREST paging needs a stable sort, and not every table has an `id`.
ORDER_BY: Mapping[str, str] = {
    "proposals": "id",
    "municipalities": "municipality_code",
    "decision_mappings": "id",
    "amnen": "label",
    "amne_shadow_evaluations": "municipality_safe_name,matter_id",
    "efterfragan": "id",
}


def fetch_all(table: str, select: str, *, page: int = SUPABASE_PAGE_SIZE, limit: int | None = None) -> Iterator[dict]:
    """Page a Supabase table over plain REST.

    `etl.load.proposals_store` pages the same way, but through the supabase-py
    client. This module deliberately does not: it must keep reading Supabase
    after Phase 1b deletes that client, and it must die with Supabase rather
    than leave a dependency behind in the pipeline.
    """
    session, base = _session()
    start = 0
    yielded = 0
    while True:
        response = session.get(
            f"{base}/rest/v1/{table}",
            headers={"Range": f"{start}-{start + page - 1}"},
            params={"select": select, "order": ORDER_BY[table]},
            timeout=600,
        )
        response.raise_for_status()
        batch = response.json()
        for row in batch:
            yield row
            yielded += 1
            if limit is not None and yielded >= limit:
                return
        if len(batch) < page:
            return
        start += page


# --------------------------------------------------------------------------
# Load
# --------------------------------------------------------------------------


def _chunks(rows: Iterable[Any], size: int) -> Iterator[list[Any]]:
    batch: list[Any] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def _load(conn, table: str, columns: Sequence[str], conflict: Sequence[str], rows: Iterable[Mapping]) -> int:
    sql = upsert_sql(table, columns, conflict)
    total = 0
    with conn.cursor() as cur:
        for batch in _chunks(rows, 500):
            cur.executemany(sql, batch)
            total += len(batch)
    conn.commit()
    return total


def _json_files(row: dict) -> dict:
    """`files` is jsonb; psycopg needs it wrapped, not handed a bare list."""
    from psycopg.types.json import Json

    if row.get("files") is not None:
        row = {**row, "files": Json(row["files"])}
    return row


def migrate(conn, *, limit: int | None = None, skip_embeddings: bool = False, log=print) -> dict[str, int]:
    counts: dict[str, int] = {}

    # municipalities first: proposals, decision_mappings and efterfragan all
    # reference safe_name.
    log("municipalities ...")
    counts["municipalities"] = _load(
        conn,
        "municipalities",
        MUNICIPALITY_COLUMNS,
        ("municipality_code",),
        (
            _pick(row, MUNICIPALITY_COLUMNS)
            for row in fetch_all("municipalities", ",".join(MUNICIPALITY_COLUMNS))
        ),
    )
    log(f"  {counts['municipalities']} rows")

    log("proposals + proposal_enrichment ...")
    # standardized_decision is read but never written: delisted_at_for needs it
    # to find ADR 0002's sentinel. Both timestamps are derived, not fetched.
    select = ",".join(
        dict.fromkeys(
            list(PROPOSAL_COLUMNS)
            + [c for c in ENRICHMENT_COLUMNS if c not in ("last_seen_in_active_feed_at", "delisted_at")]
            + ["standardized_decision"]
        )
    )
    sources: list[dict] = []
    enrichments: list[dict] = []
    for row in fetch_all("proposals", select, limit=limit):
        source, enrichment = split_proposal(row)
        sources.append(_json_files(source))
        enrichments.append(enrichment)
    counts["proposals"] = _load(conn, "proposals", PROPOSAL_COLUMNS, ("municipality_safe_name", "matter_id"), sources)
    log(f"  {counts['proposals']} proposals")
    counts["proposal_enrichment"] = _load(
        conn,
        "proposal_enrichment",
        ENRICHMENT_COLUMNS,
        ("municipality_safe_name", "matter_id"),
        enrichments,
    )
    log(f"  {counts['proposal_enrichment']} enrichment rows")

    if skip_embeddings:
        counts["embeddings"] = 0
    else:
        log("embeddings ... (paged small; 1536 doubles per Förslag)")
        loaded = 0
        with conn.cursor() as cur:
            for batch in _chunks(
                (
                    e
                    for e in (
                        embedding_row(row)
                        for row in fetch_all(
                            "proposals",
                            "id,municipality_safe_name,matter_id,embedding",
                            page=EMBEDDING_PAGE_SIZE,
                            limit=limit,
                        )
                    )
                    if e is not None
                ),
                200,
            ):
                cur.executemany(
                    "UPDATE proposal_enrichment SET embedding = %(embedding)s "
                    "WHERE municipality_safe_name = %(municipality_safe_name)s "
                    "AND matter_id = %(matter_id)s",
                    batch,
                )
                loaded += len(batch)
                log(f"  {loaded} embeddings")
        conn.commit()
        counts["embeddings"] = loaded

    log("decision_mappings ...")
    counts["decision_mappings"] = _load(
        conn,
        "decision_mappings",
        DECISION_MAPPING_COLUMNS,
        ("municipality_safe_name", "raw_decision"),
        (_pick(row, DECISION_MAPPING_COLUMNS) for row in fetch_all("decision_mappings", ",".join(DECISION_MAPPING_COLUMNS))),
    )
    log(f"  {counts['decision_mappings']} rows")

    log("amnen ...")
    counts["amnen"] = _load(
        conn,
        "amnen",
        AMNEN_COLUMNS,
        ("label",),
        (_pick(row, AMNEN_COLUMNS) for row in fetch_all("amnen", ",".join(AMNEN_COLUMNS))),
    )
    log(f"  {counts['amnen']} rows")

    log("amne_shadow_evaluations ...")
    counts["amne_shadow_evaluations"] = _load(
        conn,
        "amne_shadow_evaluations",
        SHADOW_COLUMNS,
        ("municipality_safe_name", "matter_id"),
        (
            _pick(row, SHADOW_COLUMNS)
            for row in fetch_all("amne_shadow_evaluations", ",".join(SHADOW_COLUMNS))
        ),
    )
    log(f"  {counts['amne_shadow_evaluations']} rows")

    log("efterfragan ...")
    counts["efterfragan"] = _load(
        conn,
        "efterfragan",
        EFTERFRAGAN_COLUMNS,
        ("client_token", "municipality_safe_name"),
        (_pick(row, EFTERFRAGAN_COLUMNS) for row in fetch_all("efterfragan", ",".join(EFTERFRAGAN_COLUMNS))),
    )
    log(f"  {counts['efterfragan']} rows")

    return counts


RECONCILE_SQL = """
SELECT
  (SELECT count(*) FROM municipalities)                                    AS municipalities,
  (SELECT count(*) FROM municipalities WHERE in_system)                    AS municipalities_ansluten,
  (SELECT count(*) FROM proposals)                                         AS proposals,
  (SELECT count(DISTINCT municipality_safe_name) FROM proposals)           AS municipalities_with_proposals,
  (SELECT count(*) FROM proposal_enrichment)                               AS enrichment,
  (SELECT count(*) FROM proposal_enrichment WHERE embedding IS NOT NULL)   AS embeddings,
  (SELECT count(*) FROM proposal_enrichment WHERE delisted_at IS NOT NULL) AS delisted,
  (SELECT count(*) FROM decision_mappings)                                 AS decision_mappings,
  (SELECT count(*) FROM amnen)                                             AS amnen,
  (SELECT count(*) FROM amne_shadow_evaluations)                           AS shadow_evaluations,
  (SELECT count(*) FROM efterfragan)                                       AS efterfragan,
  (SELECT count(*) FROM proposals_public)                                  AS visitor_visible,
  (SELECT count(*) FROM proposals WHERE raw_decision IS NULL)              AS raw_decision_null,
  (SELECT count(*) FROM proposals p WHERE p.raw_decision IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM decision_mappings m
                      WHERE m.municipality_safe_name = p.municipality_safe_name
                        AND m.raw_decision = p.raw_decision))              AS unmapped_hidden
"""


def reconcile(conn) -> dict[str, int]:
    with conn.cursor() as cur:
        cur.execute(RECONCILE_SQL)
        columns = [d.name for d in cur.description]
        return dict(zip(columns, cur.fetchone()))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate Supabase rows into the Neon schema.")
    parser.add_argument("--limit", type=int, default=None, help="Stop after N proposals (smoke test).")
    parser.add_argument("--skip-embeddings", action="store_true", help="Skip the slow embedding pass.")
    parser.add_argument("--report-only", action="store_true", help="Print the reconciliation and exit.")
    parser.add_argument("--database-url", default=None, help="Defaults to DATABASE_URL_UNPOOLED.")
    args = parser.parse_args(argv)

    load_env()
    url = args.database_url or direct_url()
    guard_not_production(url)

    import psycopg

    with psycopg.connect(url) as conn:
        if not args.report_only:
            migrate(conn, limit=args.limit, skip_embeddings=args.skip_embeddings)
        report = reconcile(conn)

    print("\n-- migrated corpus ---------------------------------")
    for name, value in report.items():
        print(f"{name:>24}: {value}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
