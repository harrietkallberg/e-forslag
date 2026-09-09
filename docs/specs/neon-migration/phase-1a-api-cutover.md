# Phase 1a — API cutover (Node)

**Depends on Phase 0 (already merged into your base). Runs parallel with Phase 1b —
do not touch `backend/src/` (Python), that is 1b's territory.**

Losing PostgREST means every `supabase.from(...)` call becomes SQL. ~20 sites in
`backend/api`. Files: `api/index.js`, `api/lib/connectKommunStore.js`, and all five
routes under `api/routes/`.

## The one rule

**Keep behaviour identical. One variable is moving — the data access layer — and
nothing else.** No refactors of adjacent logic, no new endpoints, no auth changes.
Language stays put: the API stays Node.

## Scope

- Replace `supabase.from(...)` with SQL over `pg` / `@neondatabase/serverless`,
  reading `DATABASE_URL` from `.env.local`. Choose pooled vs direct deliberately per
  call site and say why (see the `neon-postgres` skill).
- Reads that served visitor surfaces go through `proposals_public` — the view Phase 0
  built. Do not re-implement the Status join in JS; it belongs in the view (ADR 0009).
- Drop `has_embedding()` usage — it existed only for PostgREST (ADR 0007).
- `progress_num` ops pass-through was already removed by Phase 0. If you find a
  straggler, remove it.

## Deliberately not yours

- HTTP route tests. `api/routes/` has none and `npm test` only globs
  `api/lib/*.test.js`. That gap is filed as a ticket; **do not build it here.** Keep
  the existing `api/lib/*.test.js` suites green and extend them where your change
  makes a lib unit newly testable.
- The `ADMIN_SECRET` seam. Do not deepen it, do not add surfaces behind it.
- `connectKommun` stage/confirm split — that is Phase 3. Leave `connectKommun.js` and
  `inferVotingThreshold.js` alone beyond the mechanical data-access swap.

## Done when

Every `supabase.from(...)` in `backend/api` is gone; the API serves the same responses
it did before against your Neon dev branch; `npm test` and typecheck pass.

## Landmines Phase 0 left you (verified by the orchestrator)

These read `standardized_decision` off `proposals`. That column **no longer exists** —
Status is computed by `proposals_public` (ADR 0009). They work against Supabase today
and break the moment you cut over. They must read `proposals_public`:

- `backend/api/routes/admin-sync.js:32`
- `backend/api/lib/connectKommunStore.js:58`
- `backend/api/lib/inferVotingThreshold.js` — mechanical swap only; Phase 3 owns its logic.

Also: `createSupabaseOpsDecisionStore` is duplicated in
`backend/api/routes/admin-decision-mappings.js` and `admin-municipalities.js`, and the
same one-line edit had to be made in both. **Unify it as part of your cutover** rather
than porting the duplication to Neon.

Finally, `backend/api/lib/adminSync.test.js` and `orphanStatus.test.js` still carry
`progress_num` in fixtures. Where an assertion can no longer fail against the real
store, fix or delete it — a test that passes by accident is worse than no test.
