# Neon migration — spec set

Source of truth: `docs/handoffs/2026-09-09-neon-migration-handoff.md` and ADRs 0007–0010
(with 0002, 0005, 0006 amended/interacted). **The ADRs are the contract. Do not
re-litigate them.** If you hit a contradiction between an ADR, this spec and the
code, stop and surface it to the orchestrator rather than deciding unilaterally.

## Rules that bind every phase

1. **Stay in your worktree, on your branch.** One agent, one worktree, one branch.
   Never touch `feat/neon-migration` or any other agent's branch.
2. **Database access is the `development` Neon branch family only.** Your worktree's
   `.env.local` points `DATABASE_URL` at a Neon branch created for you. Never connect
   to the `production` branch (`br-muddy-band-b1apd9ov`). Never run the schema or the
   data migration against `production` — that apply is gated to the human.
3. **Never inline credentials.** Read them from `.env.local` / `backend/.env.local`
   (both gitignored). Never commit a connection string, key or secret, and never
   paste one into a commit message, PR body or spec file.
4. **The frontend is being redesigned separately. Do not touch `frontend/`**, except
   for the two `progress_num` type-declaration deletions Phase 0 owns.
5. **The visitor API contract does not change.** `proposals_public` keeps current
   public field names; `frontend/src/types.ts` and `toPublicProposal` need no
   reshaping. Only fewer rows come back.
6. **Do not widen the ops auth seam.** One shared `ADMIN_SECRET` gates every ops
   route and cannot express per-Kommun scope. Leave it alone; do not add surfaces
   behind it beyond those that already exist.
7. **Out of scope, do not build** (already filed as tickets): HTTP route tests,
   frontend tests in CI, running the summarizer, the 129/2,243 file-mirroring
   backlog, Göteborg's missing Röstlänk, Ämne/clustering/search work.

## Workflow every agent follows

1. Read this README, your phase spec, the handoff, and ADRs 0007–0010.
2. Implement, following the `/implement` contract:
   - Use TDD at pre-agreed seams (`/tdd` skill) where it fits.
   - Run typechecking and single test files regularly; run the full suite once at the end.
   - Commit your work to your branch.
3. Run the `/code-review` skill against `feat/neon-migration` as the fixed point,
   with your phase spec as the spec source. Fix what it finds; re-run if material.
4. Open a PR **targeting `feat/neon-migration`** (never `main`), with a body that
   lists what you did, what you deliberately did not do, and anything you had to
   surface rather than decide.
5. Report back: branch name, PR number, test/typecheck status, open questions.

## Resolved — do not re-open

- **Mark's `Avvisat` mapping is correct as it stands.** The handoff flagged that Mark's
  `Avvisat` (9 Förslag) and `2b Förslag avvisat` (1) map to *Avvisat utan publicering*,
  which ADR 0005 omits from every visitor surface, and asked whether they were really the
  visible *Genomförs ej* (CONTEXT.md lists *Avvisad* as an old label for it). The user
  confirmed on 2026-09-09 that Mark's `Avvisat` means rejected **before** publication —
  the same case as *Avvisat utan publicering*. **The mapping stands; those 10 Förslag
  leave visitor surfaces at cutover by design.** Do not change it. Piteå and Åre map
  their `Avvisat` the same way.

- **`karlshamn-1082, Antaget av nämnd → Genomförs ej`** still looks inverted. The user
  is aware and will fix it themselves. **Do not fix it, and do not build around it.**

- **`src/jobs/` belonged to Phase 1b, `backend/scripts/` to Phase 4.** The Phase 1b spec
  said both "every `.table(...)` in `backend/src`" and "`src/jobs/*` and `scripts/*` —
  Phase 4", which contradicted itself. Ruling: Phase 1b converted **data access** in
  `src/etl/` and `src/jobs/`; Phase 4 owns `backend/scripts/` and every *behavioural*
  change to the jobs. `etl/infra/supabase_client.py` survives for `backend/scripts/`
  alone. Do not re-open.
