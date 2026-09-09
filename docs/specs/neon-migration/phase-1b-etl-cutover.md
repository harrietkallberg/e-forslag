# Phase 1b — ETL and object storage cutover (Python)

**Depends on Phase 0 (already merged into your base). Runs parallel with Phase 1a —
do not touch `backend/api/` (Node), that is 1a's territory.**

## Scope

1. **~20 `.table(...)` sites in `backend/src` become `psycopg`.** Read `DATABASE_URL`
   from `.env.local`. Language stays put: the ETL stays Python.

2. **`src/etl/infra/storage_client.py` moves to an S3 SDK against Neon Object
   Storage.** Object storage is already enabled on the branch. Files must branch with
   the database so a branched proposal row's `storage_url` still resolves (ADR 0007) —
   see the `neon-object-storage` skill.

3. **Copy the mirrored objects: 129 of them.** 2,243 file entries exist, but only 129
   were ever mirrored. Copy those 129 and report the count you actually moved.

## The one rule

**Keep behaviour identical. One variable is moving.** No pipeline redesign here —
reworking `sync_proposals.py` is Phase 2's job, and repointing the jobs and scripts is
Phase 4's. Restrict yourself to the data-access and storage-client swap.

## Deliberately not yours

- The file-mirroring backlog (129 of 2,243). Filed as a ticket. Copy the 129 that
  exist; **do not go fetch the missing 2,114.**
- Ämne, clustering and search work — the ADR 0008 enrichment split means a re-ingest
  never threatens it. Filed as tickets.
- `src/jobs/*` and `scripts/*` — Phase 4.
- The `amne.py` vocabulary typo — Phase 4 owns it.

## Done when

Every `.table(...)` in `backend/src` is gone; `storage_client.py` talks to Neon Object
Storage; the 129 objects are copied and counted; the Python test suite and typecheck
pass.
