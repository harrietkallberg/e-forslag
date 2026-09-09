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

## Landmines Phase 0 left you (verified by the orchestrator)

**`progress_num` no longer exists in the schema, but the Python ETL still writes it.**
Phase 0's scope was the six files the handoff named; the ETL was always yours. These
sites will fail against the new schema:

- `backend/src/etl/load/proposals_store.py:55` — upserts a `progress_num` column that
  is gone. **This one breaks loudly.**
- `backend/src/etl/transform/decision_mapping.py:48,54,59,61,63,73,86` — stamps
  `progress_num` and `standardized_decision` onto proposals. Status is now computed on
  read; the stamping goes.
- `backend/src/etl/transform/normalize.py:47`, `extract/url_fetch.py:175`,
  `extract/gbg_fetch.py:50` — carry `progress_num` through the pipeline.

`decision_mapping.py`, `normalize.py`, `url_fetch.py` and `gbg_fetch.py` also read or
write `standardized_decision` on `proposals`. Same fix: it is derived on read now.

**Do not delete `decision_mapping.py`'s `voting_active` rule without reading ADR 0011.**
Its "still-open proposals always mean Röstning pågår" behaviour moved into
`proposals_public`; the view now owns it. Remove the stamping, keep the meaning.

Their tests carry the same fixtures (`tests/etl/transform/test_decision_mapping*.py`,
`tests/etl/load/test_reconcile*.py`, `tests/jobs/test_sync_write_mode.py`). Update them
to the new shape rather than deleting coverage.
