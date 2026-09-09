# Phase 5 — the ops surface catches up with stage/confirm

Phases 0–4 cut the backend over and split connect into *stage* and *confirm* (ADR 0010).
`frontend/` was frozen throughout by rule 4 of this spec set's README, so the ops page
never followed. The result is a surface that misdescribes the backend in four ways and
whose second step is unreachable. This phase fixes exactly that surface.

**Rule 4 is lifted for this phase, and only for the ops surface.** The user lifted it
deliberately on 2026-09-09 after the drift below was traced. Visitor surfaces stay
untouched: `proposals_public` keeps every public field name, and a survey of the four
endpoint families the frontend calls (`/api/proposals`, `/api/municipalities`,
`/api/efterfragan`, `/api/admin`) found drift in `/api/admin` alone. **Do not "align"
anything else.**

## The drift, as measured

1. `ConnectKommunResult` (`frontend/src/lib/adminApi.ts:19-23`) declares
   `threshold_inference` and `inferred_voting_threshold`. The backend returns
   `troskel_estimate` (an object) and `troskel_estimate_reason`. The page reads the old
   fields at `FancyCatOps.tsx:215-219`; both are `undefined`.
2. `OpsMunicipality` has no `staged_at`, `staging_age_hours` or `staging_expires_at`, so
   staging is invisible. CONTEXT.md's **Staged kommun** entry requires the opposite:
   staging "is shown to operators with its age".
3. There is **no client for `POST /:safeName/confirm`**. Nothing can become Ansluten.
4. `FancyCatOps.tsx:101-102` still sends `voting_threshold` and
   `voting_threshold_manually_verified` on connect, and still renders an input for them.
   `admin-municipalities.js:118` no longer reads either. The operator fills in a field
   that does nothing.

## Part 1 — stage

Connect stages. Drop the two dead body fields and the Tröskel input that feeds them; the
number belongs to confirm now. On success, show the estimate: its `troskel`, and its
agreement share as the operator's confidence signal.

When `troskel_estimate.likely_changed` is true, say the Kommun **probably changed its
Tröskel** during the period covered — not that the estimate is unreliable. ADR 0010 is
explicit: "a weak score usually means the Kommun changed its Tröskel during the period,
so the ops surface should say that rather than implying the estimate is wrong." Phase 3
emitted this flag with no consumer; you are the consumer.

## Part 2 — confirm

**Reachable from the kommun list**, not only from the connect result. A staging lasts 14
days and may be confirmed in a later session; a confirm that lives only in the form's
success state is unreachable the moment the tab closes, which makes the window
pointless. Staged kommuner in the list show their age and expiry. Offer confirm inline
after staging too — same action, two entry points.

**The Tröskel field is pre-filled**, labelled with where the number came from, and the
operator accepts or overrides. ADR 0010's "accepts or overrides it" reads as
accept-or-change, not type-from-scratch. What it is pre-filled *from* depends on what the
payload in hand actually carries — see Amendment 1:

- the **estimate**, when this session staged the Kommun, shown with its agreement share;
- else the Kommun's previously **confirmed** Tröskel, labelled as such — gated on
  `voting_threshold_manually_verified`, so a number nobody approved is never presented as
  the Kommun's own word;
- else **empty**, saying that the estimate comes from staging.

Confirm sends `{ troskel }`. It is required — confirming *is* the operator saying what
the number is.

### When there is no estimate

`troskel_estimate` is null with a `troskel_estimate_reason` of `no_history`,
`no_candidate` or `sync_failed`.

- **`no_history` / `no_candidate`** — empty field, plain Swedish saying why there is no
  estimate, operator types the number and confirms. This is not an error state: a kommun
  whose Förslag have not yet reached a decided outcome legitimately has no history, which
  is every kommun's first connection.
- **`sync_failed`** — **offer no confirm at all.** Show the sync error and a re-stage.
  ADR 0006 forbids publishing on a failed sync, `confirmKommun`'s `hasStagedMirror` guard
  returns 409 for it, and offering an action that cannot succeed is worse than not
  offering it.

### The other refusals

`confirmKommun` has four 409s and a 400. Handle them as states the operator can act on,
not as raw error text: not staged; staging expired (the response says whether it was
reverted or discarded); no successful mirror yet; and a missing-or-invalid Tröskel, which
`readConfirmedTroskel` distinguishes.

## Part 3 — the guards

Neither existing guard would have caught this drift. `tsc -b` sees a self-consistent
frontend; the tests mock the API. Both are added, and only one of them closes the seam.

- **`.github/workflows/frontend-tests.yml`** — `tsc -b` and `vitest run`, path-triggered
  on `frontend/**` and on the workflow file, mirroring `backend-tests.yml`'s shape.
  `frontend/` has no CI today. This protects the new flow from regression; it does not
  close the seam.
- **A contract fixture, generated by a backend test.** A backend test asserts the real
  ops payload builders produce a canonical JSON committed to a shared path; a frontend
  test asserts `OpsMunicipality` and `ConnectKommunResult` accept that JSON. A backend
  rename reddens the backend test first; regenerating the fixture then reddens the
  frontend. **That two-step is the whole point** — do not hand-write the fixture, and do
  not have the frontend import backend internals. See ADR 0012.

## Deliberately not yours

- **Visitor surfaces.** Three of the four endpoint families are unchanged. Do not touch
  them, and do not "tidy" `types.ts` beyond what the contract test requires.
- **The auth seam.** One shared `ADMIN_SECRET` gates every ops route and cannot express
  per-Kommun scope. `POST /:safeName/confirm` already exists — you are writing its
  client, not adding a surface. **Add no further surfaces behind that secret.**
- **The per-Kommun mapping view.** The user intends one; do not build it, do not
  foreclose it.
- **The decision-mapping panel.** It works against an unchanged API. Leave it.

## Done when

Connect stages and shows the estimate with its agreement share; a staged kommun is
confirmable from the list, with its age and expiry visible, and inline after staging;
the Tröskel is pre-filled from the best source the payload carries (Amendment 1) and
required on confirm; all three
no-estimate reasons behave as specified and `sync_failed` offers no confirm; the dead
connect fields and their input are gone; `frontend-tests.yml` runs `tsc -b` and vitest;
the generated fixture is asserted from both sides; the whole suite and typecheck pass.

## Notes

- **`FancyCatOps.test.tsx` is 406 lines written against the one-step flow.** Much of it
  is now wrong rather than merely incomplete. Rewrite what the new flow invalidates
  rather than patching around it — but **do not weaken or delete a test to make a change
  pass**, and say in your report which tests you removed and why.
- The estimate's number is `troskel`, not `threshold`. `voting_threshold` is the storage
  label, and CONTEXT.md's **Tröskel** entry lists it under `_Avoid_` at product level.
  The column keeps its name; the payload and the UI do not borrow it.
- Swedish is the product language on this surface. Match the page's existing voice.

## Amendments

**2026-09-09 — the pre-fill source, and one backend change.** Two clauses of this spec as
first written were wrong. The user ruled on both.

- *An estimate cannot pre-fill a confirm reached from the kommun list.* This spec asked
  for the Tröskel field to be "pre-filled with the estimate" **and** for confirm to be
  reachable from the list. Those cannot both hold: `troskel_estimate` exists only in a
  *staging* response, because the estimate is computed from a Kommun's vote history, which
  the list route does not read. Computing it for every row on every list load is worse
  than the alternative, and having the list carry one would need a backend change this
  phase did not have. **This was a defect in the spec, not in the implementation** — both
  review axes said so independently, and the implementor surfaced it rather than quietly
  resolving it, which is what the README asks for. The three-tier fallback above is what
  the existing payloads allow, and it is what ships.
- *The phase needed one backend change after all.* This spec scoped Phase 5 to the
  frontend, but Part 2 requires the operator to be told whether an expired staging was
  **reverted** or **discarded** — opposite outcomes, one keeping the Kommun Ansluten with
  its Förslag and one deleting them. All four of `confirmKommun`'s refusals share status
  409, so the only handle the page had was the backend's English prose, which it matched
  on and a test pinned. `confirmKommun`'s refusal bodies now carry a machine-readable
  `reason` (`not_staged`, `expired_discarded`, `expired_reverted`, `no_mirror`,
  `troskel_missing`, `troskel_invalid`), and the contract fixture gained a
  `confirm_refusals` block so the new field is pinned from both sides like everything
  else. Naming an existing route's error is not a new surface behind `ADMIN_SECRET`, so
  README rule 6 is intact.
