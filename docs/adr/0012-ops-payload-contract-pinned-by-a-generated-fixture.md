# The ops payload contract is pinned by a backend-generated fixture

The shape of `/api/admin`'s responses is pinned by a canonical JSON fixture that a
backend test generates and asserts against the real payload builders, and that a frontend
test asserts its own types accept. Neither side may hand-write it, and the frontend may
not import backend internals to avoid it.

The ops surface drifted from the backend silently through the whole Neon migration.
Phase 3 renamed `inferred_voting_threshold`/`threshold_inference` to
`troskel_estimate`/`troskel_estimate_reason`, added `staged_at`, `staging_age_hours` and
`staging_expires_at`, stopped reading `voting_threshold` on connect, and added a confirm
route. `frontend/src/lib/adminApi.ts` learned none of it. Nothing went red, because
nothing could: the frontend's types were internally consistent and its tests mocked the
API, so `tsc -b` and vitest both saw a healthy program describing a backend that no
longer existed. The drift surfaced only because a human read both sides.

## Consequences

- **A backend rename reddens the backend test first, and the frontend second.** The
  backend test fails on the fixture it no longer produces; regenerating the fixture then
  fails the frontend test whose types no longer accept it. The two-step is deliberate —
  it makes the frontend's assumptions part of the cost of a backend rename, at the moment
  the rename is made rather than at the next hand-audit.
- **The fixture is generated, never authored.** A hand-written fixture is a third copy
  and reintroduces exactly the failure it is meant to catch, silently.
- **The frontend does not import backend modules.** Importing the real builders would be
  truer still and needs no fixture, but it couples the frontend build to backend
  internals and would not survive the API being reimplemented in another language. The
  repo already keeps a Python ETL and a Node API side by side; a JSON artefact is the
  form that outlives either.
- This pins *shape*, not behaviour. A backend that returns the right fields with wrong
  values still passes. Contract drift is the failure this addresses; correctness stays
  with each side's own tests.
- The visitor API is not covered by this. Its contract is pinned differently — it does
  not change at all (`docs/specs/neon-migration/README.md` rule 5, since amended by
  ADR 0015 for one additive field, `utfall`), and `api/lib/pgTimestamp.js` pins even the
  string form of its timestamps. If the visitor contract ever does start moving, this is
  the pattern to extend.

## Considered Options

- **A shared types package** — rejected for now: it is the right answer if a third
  consumer appears, but a package boundary for one producer and one consumer is
  ceremony, and the backend is JSDoc-typed JS with no `.d.ts` to export.
- **Frontend imports the backend builders directly** — rejected: see above. Truest, but
  couples the builds and needs vitest configured to resolve outside its root.
- **Rely on code review** — rejected: this is precisely what happened, and the drift ran
  through five phases and four merged PRs before anyone noticed.
