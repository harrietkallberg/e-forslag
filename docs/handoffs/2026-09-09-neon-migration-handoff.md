# Handoff — Neon migration + ingest pipeline rework

**For:** an orchestrator agent spawning implementor agents.
**Repo:** `C:\Users\harri\Desktop\dev\repos\mittmedborgarforslag` (branch `main`).
**Produced by:** a `/grill-with-docs` session, 2026-09-09. Ten decisions were settled with the user and recorded as ADRs — read those first, they are the contract.

## Read before planning

| Path | Why |
|---|---|
| `docs/adr/0007-neon-replaces-supabase.md` | Vendor move, object storage, migrate-not-re-ingest |
| `docs/adr/0008-source-ingest-derived-ownership.md` | Schema shape: source / ingest-owned / derived |
| `docs/adr/0009-status-derived-from-decision-mappings.md` | Status by join, fail closed, DR consequence |
| `docs/adr/0010-troskel-estimated-and-operator-confirmed.md` | New estimator, stage/confirm split (amends ADR 0006) |
| `docs/adr/0002`, `0005`, `0006` | Amended or interacted with by the above |
| `CONTEXT.md` | Glossary. **Tröskel** and **Staged kommun** were added this session |

Do not re-litigate the ADRs. If an implementor hits a contradiction, surface it rather than deciding unilaterally.

## Already done — do not redo

Neon CLI installed and authenticated; MCP server installed; repo linked to project `raspy-scene-89012774`, branch `production` (`br-muddy-band-b1apd9ov`, eu-central-1, Postgres 18). `neon.ts` holds an empty `defineConfig({})`; `neon deploy` is clean. Object storage is **enabled** on the branch. Connection verified: database `neondb`, **public schema empty**. Credentials live in `.env.local` (gitignored) as `DATABASE_URL` / `DATABASE_URL_UNPOOLED` — reference them, never inline them.

Uncommitted at handoff time: `.gitignore`, `CONTEXT.md`, `skills-lock.json` modified; `.claude/`, `bun.lock`, `neon.ts`, `package.json` untracked.

## Phases

### Phase 0 — schema definition. Blocks everything. Single agent.

There is no `CREATE TABLE proposals` anywhere in the repo — migrations 004/006/007/010 ALTER a table nothing creates, so the database cannot be built from source. Write the new schema per ADR 0008 as the Neon migration itself; the schema reconstruction and the migration script are the same deliverable.

Drift to resolve while doing it:
- Live `proposals` has an `updated_at` column absent from both the migrations and `frontend/src/types.ts`.
- Migration 001 creates `liked_proposals` and `user_proposals`; both return 404 in production. Drop them.
- `decision_mappings` is defined with `raw_label`/`category` in migration 003 but used as `raw_decision`/`standardized_decision` in migration 008 and all code. Define it once, correctly.
- Two migrations are both numbered 007.
- **Drop `progress_num`** (ADR 0009). It is not carried into the new schema, not stored on `decision_mappings`, and not exposed by `proposals_public`. Remove it from `frontend/src/types.ts:27` and `frontend/src/lib/adminApi.ts:60` (type declarations only, nothing reads them) and from the ops pass-through in `api/lib/opsDecisionMappings.js`, `api/routes/admin-decision-mappings.js`, `api/routes/admin-municipalities.js`, `api/routes/admin-sync.js`. This is the one visitor-adjacent shape change in the migration, and it is safe because no surface renders it.

### Phase 1 — cutover. Depends on Phase 0. Two agents in parallel.

- **API:** ~20 `supabase.from(...)` sites in `backend/api` become SQL over `pg` / `@neondatabase/serverless`. Files: `api/index.js`, `api/lib/connectKommunStore.js`, and all five routes.
- **ETL:** ~20 `.table(...)` sites in `backend/src` become `psycopg`. Plus `src/etl/infra/storage_client.py` moves to an S3 SDK against Neon Object Storage — 129 objects to copy (2,243 file entries exist, but only 129 were ever mirrored).

Keep behaviour identical here; one variable moving. Languages stay put — Python ETL, Node API. Drop `has_embedding()`.

### Phase 2 — ingest pipeline. Depends on Phase 1.

Rework `src/jobs/sync_proposals.py`: per in-system Kommun, fetch active and archived feeds from `municipalities`, land the raw payload as JSONB before transforming, upsert source columns only, reconcile absences into `delisted_at`. Add a `sync_runs` table (Kommun, started/finished, rows seen, rows upserted, status, error) with per-Kommun isolation so one broken feed cannot fail the whole run.

Then **run the ingest and diff it against the migrated data.** This is the ADR 0007 verification and the only way to learn whether archived feeds truncate.

### Phase 3 — connect flow. Depends on Phase 1; independent of Phase 2.

Split `connectKommun` into *stage* and *confirm* per ADR 0010, and replace `inferVotingThreshold`.

A validated estimator already exists — for each Kommun choose the smallest value divisible by 5 that minimises `(failed with votes >= T) + (passed with votes < T)`, reporting agreement share as confidence. Verified output to test against:

```
goteborg-1480   200  98.2%     bollnas-2183     25  99.5%
gavle-2180       50  95.7%     ostersund-2380   25  97.5%
hudiksvall-2184  35  96.8%     motala-583      140  88.0%
```

49 of 53 Kommuner get a candidate. The current adjacency rule gets 0. Göteborg's 200 matches Göteborgsförslaget's published threshold.

### Phase 4 — scripts and jobs. Mostly parallel with Phase 3.

- `src/jobs/check_decision_mappings.py` — escalate warning to failure; unmapped now means hidden.
- `src/jobs/embed_classify_proposals.py` — repoint to `proposal_enrichment`.
- `scripts/backup_decision_mappings.py`, `scripts/backup_municipality_urls.py` — repoint to Neon, write to a **tracked** path, run on a CI schedule that commits changes. They currently write into gitignored `backend/data/`, so the "backup in the repo" their docstrings promise has never existed; the newest is five weeks stale.
- Configure a Neon snapshot schedule — none exists, and free-plan history retention is 6 hours.
- `scripts/map_decisions.py` — retire, but only after the human mapping pass below.
- Fix `backend/src/etl/transform/amne.py:26`: `COSINE_EXCLUDED_AMNEN` contains `"Övrigt/annat"`, production says `"Övrigt/Annat"`. The exclusion never fires, so 300 Förslag across 44 Kommuner were cosine-assigned the junk-drawer label ADR 0003 forbids. `tests/etl/transform/test_amne.py:544` passes only because it hardcodes the same typo — anchor the test to the real vocabulary.

## Human tasks — not for an agent

**Label mapping — largely done, verify before cutover.** Ten `raw_decision` values covering 143 Förslag were unmapped; the user mapped them on 2026-09-08/09 across sundbyberg-183, motala-583, tierp-360, mark-1463, arvidsjaur-2505 and finspang-562. Two things to confirm rather than assume:

- Mark's `Avvisat` (9 Förslag) and `2b Förslag avvisat` (1) were mapped to **Avvisat utan publicering**, which ADR 0005 omits from every visitor surface — so those 10 disappear at cutover by design. Piteå and Åre map their `Avvisat` the same way, so it is plausible, but CONTEXT.md also lists *Avvisad* as an old label for the visible **Genomförs ej**. Confirm with the user; do not silently change it.
- Those two rows carry `progress_num = 1` where every comparable row is null. Dropping `progress_num` (ADR 0009) resolves this without a data fix.

Note that mapping alone does **not** update `proposals` under the old schema — `map_decisions.py` only inserts into `decision_mappings`, so the 143 rows still show NULL Status in Supabase. That is expected and resolves itself once Status is computed by join.

**Credential rotation at decommission.** When Supabase is turned off after the Phase 2 diff: revoke the Neon MCP API key (`neon api-keys revoke 3322645` — account-wide, written into five agent config files, re-mint with `neon mcp`) and rotate the Vercel AI Gateway key in `backend/.env.local`. The Supabase publishable and service-role keys need no action; they die with the project. The user has accepted current exposure until then — do not treat it as an incident.

**One pre-existing mapping looks inverted:** `karlshamn-1082, Antaget av nämnd → Genomförs ej` (2026-08-05). "Adopted by the committee" mapping to "will not be implemented" reads backwards. Raise it; do not fix unilaterally.

**Repository settings before the merge to `main`.** Scheduled workflows run from the default branch, so both of these are silent until the migration lands and then fail on the first cron.

- **Add the `DATABASE_URL` repository secret** — the pooled Neon connection string. Phase 1b replaced every `.table(...)` with SQL, so `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` get these jobs nothing. Four workflows read the secret: `sync-proposals`, `check_decision_mappings`, `backup-reference-data` and `embed-classify-proposals`. Only the **first three actually run on a schedule** — `embed-classify-proposals.yml` has its `schedule:` and `workflow_dispatch:` blocks commented out, so it runs on nothing today and is the one that will not tell you the secret is missing. `GOTEBORG_API_KEY`, `API_SYNC_URL`, `SYNC_TOKEN`, `AI_GATEWAY_API_KEY` and `ANTHROPIC_API_KEY` are unchanged; no new secret names were invented.

- **Add the four Neon Object Storage secrets** — `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`, `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, from
  `neon env pull --branch production`. They are Neon's S3-compatible storage, not
  Amazon. `jobs.sync_proposals` calls `create_object_store()` unconditionally at
  start-up, so without them the sync dies before fetching a single feed — this is
  exactly how the first real run against Neon failed on 2026-09-09. Only
  `sync-proposals.yml` needs them; the other jobs never touch the object store.
- **Let `github-actions[bot]` push to the default branch.** `.github/workflows/backup-reference-data.yml` commits `backend/backups/` and pushes straight to the default branch — that push *is* the backup (ADR 0009). Branch protection or a ruleset on `main` that requires a pull request, a review or a status check will reject it, and the workflow will fail every night at 08:00 UTC. Either leave the default branch unprotected for this path or add a bypass for `github-actions[bot]`. Changing repository protection is a human decision, so no agent has touched it; the workflow already has `contents: write` and retries on a race, which is everything the *workflow* side can do.

**The Neon snapshot schedule is not being configured — decided, not open** (blocked found by Phase 4 on 2026-09-09; settled by the user the same day). ADR 0007 and the Phase 4 spec both ask for one. It cannot be had on this plan:

- `set_snapshot_schedule` returns `HTTP 404 backup schedule creation is not enabled for this project`. The subscription is `free_v3` and scheduled backups are a paid feature. `history_retention_seconds` is still 21600 — the six hours ADR 0007 recorded.
- Manual snapshots exist but only on the root branch: one taken of a child branch returns `HTTP 400 not allowed to snapshot non-root branch`. The only snapshottable branch is therefore `production` (`br-muddy-band-b1apd9ov`), which no agent may touch. `list_snapshots` returns `[]` — none has ever been taken.

**The decision: accept the six-hour history-retention window.** No plan upgrade, and no CI workflow taking snapshots through the Neon API.

Why it is defensible. The recovery story splits the corpus in two, and only one half is irreplaceable. The Förslag themselves are re-scrapable — `sync_proposals` reads them back out of the Kommun feeds, which is what it does every night anyway. `decision_mappings` and the per-Kommun feed configuration are not: every row is a human judgement or an operator entry, and ADR 0009 made the first load-bearing, since Status is now a join onto it and losing the table hides 5,847 of 7,579 Förslag rather than merely un-styling them. Those are the rows six hours of history would actually lose for good, and they are now exported to tracked `backend/backups/` and committed daily by `.github/workflows/backup-reference-data.yml` — an off-platform copy that survives losing the Neon account entirely, and a diffable audit trail besides.

The cost being accepted, stated plainly: **`proposal_enrichment` is not covered.** Embeddings and generated summaries are neither re-scrapable nor backed up, so losing the database more than six hours after the fact means recomputing them, at the cost of a full embedding run (7,394 embeddings today) plus whatever summaries exist by then. That is money and time, not data loss, which is why it was judged acceptable.

The rejected alternatives, recorded so they are not re-proposed:

1. **Upgrade the plan**, after which one call configures a schedule against the root branch — a week of dailies and a month of weeklies:
   ```
   neon snapshot schedule set --project-id raspy-scene-89012774      --branch-id br-muddy-band-b1apd9ov      --frequency daily  --hour 3 --retention-seconds 604800      --frequency weekly --day 1 --hour 3 --retention-seconds 2592000
   ```
   Equivalently, MCP `set_snapshot_schedule` with
   `[{"frequency":"daily","hour":3,"retention_seconds":604800},{"frequency":"weekly","day":1,"hour":3,"retention_seconds":2592000}]`.
   03:00 UTC puts each snapshot an hour ahead of the 04:00 sync, so the day's copy predates the day's writes. Rejected on cost; this is the call to make if the plan ever changes.
2. **Take snapshots from CI on the free plan**, with a scheduled workflow POSTing to `/api/v2/projects/raspy-scene-89012774/branches/br-muddy-band-b1apd9ov/snapshot` with an `expires_at`. **Rejected on security**, not effort: it needs a repository secret holding a Neon API key, which is account-wide — the same class of credential the decommission step above plans to revoke — and an account-wide key sitting in GitHub Actions buys a snapshot at the price of a much larger blast radius. Phase 4 did not build it and no later phase should.

**Settled, 2026-09-09.** ADR 0007 read "a snapshot schedule must be configured", which this decision contradicted. The user authorised the amendment; it is recorded in `docs/adr/0007-neon-replaces-supabase.md` under *Amendment, 2026-09-09 — the six-hour window is accepted*, and points back here for the rationale and the rejected alternatives.

## Facts established this session

- 7,578 Förslag across 53 Kommuner; 7,394 have embeddings; corpus spans 2017-04 to 2026-11.
- History depth varies sharply: Göteborg from 2017, Hudiksvall 2019, Gävle and Sundsvall only from 2024-02. Phase 2's diff answered it: adoption, not truncation, everywhere except Gävle, whose archive serves nothing on or before 2024-09-14. Göteborg was censused on 2026-09-09 and its feed still reaches 2017-04-16.
- All 5,847 non-Göteborg `rostlank` values match `{base_url}/show/{matter_id}` exactly. All 1,732 Göteborg rows have **NULL** rostlank, so CONTEXT.md's Göteborg shared-portal rule is unimplemented.
- Göteborg has summaries and no descriptions; every other Kommun the reverse. `summary_status='pending'` for all 5,846 non-Göteborg rows — the summarizer has never run.
- On Supabase, `proposals` was readable in full with the publishable key, including the 710 rows ADR 0005 forbids showing. Neon removes this structurally. Do not reintroduce a public data API.

## Direction to not design against

The user intends a per-Kommun mapping view where a municipal employee drags their own raw labels onto the national Status set, seeding rather than perfecting today's mappings. Do not build it, but do not foreclose it: remapping must take effect on read (which ADR 0009 already gives), and the eventual editor is not the single-secret operator this codebase assumes. Today one shared `ADMIN_SECRET` bearer token gates every ops route and cannot express "a Mark employee may edit Mark only". Leave that seam alone rather than deepening it — in particular, do not add more surfaces behind the same shared secret than already exist.

## Out of scope — file as tickets, do not build

HTTP route tests (`api/routes/` has none; `npm test` only globs `api/lib/*.test.js`). Frontend tests in CI (15 test files exist; `backend-tests.yml` path-triggers on `backend/**` only). Running the summarizer. The file-mirroring backlog, 129 of 2,243. Göteborg's missing Röstlänk. Ämne, clustering and search work — the enrichment split means a re-ingest never threatens it.

## Suggested skills

- `domain-modeling` — before touching `CONTEXT.md` or adding an ADR.
- `neon-postgres` — connections, pooled vs direct, migrations.
- `neon-postgres-branches` — test Phase 0 and the data migration on a branch before touching `production`.
- `neon-object-storage` — the `storage_client.py` rewrite.
- `tdd` — for the Phase 3 estimator, which has validated expected output to test against.
- `code-review` — before cutover.
- `to-tickets` — for the out-of-scope list.

## Assumptions the user accepted

Hard cutover, no dual-write; Supabase stays idle until the Phase 2 diff confirms parity, then is decommissioned. Python ETL and Node API both stay. Daily sync stays on GitHub Actions cron. `sync_runs` is in scope. The visitor API contract does not change — `proposals_public` keeps current field names, so `frontend/src/types.ts` and `toPublicProposal` need no reshaping; only fewer rows come back. The frontend is being redesigned separately and is not to be touched.
