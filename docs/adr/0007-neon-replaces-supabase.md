# Neon replaces Supabase for Postgres and file storage

Mitt Förslag moves its database and its bifogade filer from Supabase to Neon (`raspy-scene-89012774`, eu-central-1), because Supabase pauses an inactive free project until an operator manually restores it, while Neon suspends compute and resumes it automatically on the next connection. Neon Object Storage takes over the `proposal_files` bucket rather than a third provider, so files branch with the database and a branched proposal row's `storage_url` still resolves. Existing rows are migrated and transformed into the new schema rather than re-ingested from source: per-Kommun history depth varies from 2017 (Göteborg) to 2024 (Gävle, Sundsvall), and until a re-ingest has been diffed against the migrated data we do not know whether that reflects when each Kommun started or how far its `archiveddata` feed still reaches — deleting first would make the answer unrecoverable.

## Consequences

- Losing PostgREST means every `supabase.from(...)` call becomes SQL: ~20 sites in `backend/api`, ~20 in `backend/src`. The Node API becomes the only door to the data, which structurally removes the anon-key exposure that made `proposals` publicly readable.
- `has_embedding(proposals)` (migration `007_amne_sync_has_embedding.sql`) existed only for PostgREST and is dropped.
- The free plan retains 6 hours of history (`history_retention_seconds: 21600`), so a snapshot schedule must be configured — see ADR 0009 for why that matters more than it used to.

## Considered Options

- **Stay on Supabase** — rejected: the pausing is the reason for the move.
- **Keep Supabase purely as a bucket** — rejected: it keeps the pausing dependency alive for exactly the assets visitors load.
- **Cloudflare R2 or Vercel Blob** — rejected: a third provider, and one shared bucket across all branches leaves dangling attachment URLs on any branch.
- **Re-ingest from source into an empty schema** — rejected: silently destroys history if any archived feed serves a rolling window.
