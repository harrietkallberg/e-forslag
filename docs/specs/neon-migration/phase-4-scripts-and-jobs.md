# Phase 4 — Scripts, jobs and backups

**Depends on Phase 1 (merged into your base). Runs mostly parallel with Phase 3 —
do not touch `connectKommun`, `inferVotingThreshold` or the ops connect routes.**

## 1. `src/jobs/check_decision_mappings.py` — warning becomes failure

An unmapped label used to be a cosmetic gap. Under ADR 0009 it is an **outage for those
rows** — unmapped now means hidden from visitors. Escalate the warning to a failure.

## 2. `src/jobs/embed_classify_proposals.py` — repoint to `proposal_enrichment`

Derived data moved out of `proposals` under ADR 0008.

## 3. The two backup scripts — repoint, track, schedule

`scripts/backup_decision_mappings.py` and `scripts/backup_municipality_urls.py`:

- Repoint to Neon.
- **Write to a tracked path.** They currently write into gitignored `backend/data/`, so
  the "backup in the repo" their docstrings promise **has never existed** — the newest
  file is five weeks stale.
- **Run on a CI schedule that commits the changes.**

This matters more than it looks. Per ADR 0009, `decision_mappings` is now load-bearing:
it no longer only styles Förslag, it decides whether they *exist* for visitors — losing
the table hides 5,847 of 7,578 rows. It is also **the only data in the system that
cannot be re-scraped**, since every row is a human judgment. The committed copy is an
off-platform backup that survives losing the Neon account, and a diffable audit trail of
mapping changes.

## 4. Configure a Neon snapshot schedule

None exists, and the free plan retains **6 hours** of history
(`history_retention_seconds: 21600`). Configure it against the project; do not disturb
the `production` branch's data.

## 5. Fix `backend/src/etl/transform/amne.py:26`

`COSINE_EXCLUDED_AMNEN` contains `"Övrigt/annat"`; production says `"Övrigt/Annat"`.
**The exclusion never fires**, so 300 Förslag across 44 Kommuner were cosine-assigned
the junk-drawer label ADR 0003 forbids.

`tests/etl/transform/test_amne.py:544` passes **only because it hardcodes the same
typo**. Fixing the constant without fixing the test just moves the lie. **Anchor the
test to the real vocabulary** so it cannot pass against a value production does not use.

Report how many of the 300 mislabelled Förslag your fix would re-classify; do not
back-fill them unless it falls out of the enrichment job naturally.

## 6. `scripts/map_decisions.py` — retire, but not yet

**Blocked on a human mapping pass. Do not delete it in this phase.** Leave it in place
and note in your PR that retirement is pending. (For context: mapping alone does not
update `proposals` under the old schema — `map_decisions.py` only inserts into
`decision_mappings` — which is why 143 rows still show NULL Status in Supabase. That
resolves itself once Status is computed by join.)

## Done when

Items 1–5 are done, item 6 is deliberately left undone and flagged, the `amne` test is
anchored to the real vocabulary, and tests and typecheck pass.

## Landmine Phase 0 left you (verified by the orchestrator)

`progress_num` is gone from the schema, but both scripts still select and write it:

- `backend/scripts/backup_decision_mappings.py:12,64,68,90`
- `backend/scripts/map_decisions.py:8,16,93,98,105,107,108,121,184,191,194,197`

For `backup_decision_mappings.py` this is part of your repoint — drop the column.
For `map_decisions.py`, which you are **not** retiring yet, leave the file working
against whatever it targets and note the `progress_num` references in your PR; do not
half-migrate a script that is pending retirement.
