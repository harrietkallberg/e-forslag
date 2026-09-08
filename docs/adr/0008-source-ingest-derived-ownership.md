# Source-owned, ingest-owned and derived data are separated by table

Every column on a Förslag belongs to exactly one writer. **Source-owned** columns mirror what the Kommun published and only the sync may write them (title, description, summary, concerns, send_to, end_date, votes, raw_decision, voting_active, files); they are not immutable, since votes and voting_active change daily, but nothing else may touch them. **Ingest-owned** columns are constructed by the ingest at aggregation time and written once on insert, never rewritten — currently only `rostlank`, so that a Kommun changing `base_url` or being disconnected cannot rewrite the vote links of Förslag aggregated years earlier. **Derived** data is everything Mitt Förslag computes (Ämne, embeddings, generated summaries, delisting) and lives in a separate `proposal_enrichment` table keyed by `(municipality_safe_name, matter_id)`, so that a full re-ingest cannot damage it by construction rather than by convention. Visitor reads go through a `proposals_public` view that composes the three, keeping the existing public field names.

## Consequences

- ADR 0002's orphan handling can no longer stamp `standardized_decision` onto the row. Reconcile records `last_seen_in_active_feed_at` and `delisted_at` in enrichment, and the view resolves *Ej längre listad* from them — delisting becomes an auditable timestamp instead of a string overwrite.
- Re-running the ingest from scratch is a safe operation, which is what makes the ADR 0007 migrate-then-diff verification possible at all.

## Considered Options

- **One table, sync writes an explicit column whitelist** — rejected: the guarantee lives in code review, and the sync already does a broad upsert today.
- **One table, column-level GRANTs to a sync role** — rejected for now: database-enforced like the separate table, but costs two roles and two connection strings, and surfaces mistakes as permission errors rather than as a boundary. Available later if the enrichment split proves insufficient.
- **Deriving `rostlank` in the view from `municipalities.base_url`** — rejected: consistent with the mapping join, but rewrites all 5,847 historical vote links the moment an operator edits `base_url`, and cannot express Göteborg's shared-portal exception.
