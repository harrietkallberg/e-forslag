# Status, Utfall and the ops page: spec set

Source of truth: **ADR 0015** (Status and Utfall are separate axes), with ADR 0005, ADR 0009 and ADR 0012 still binding where 0015 doesn't amend them, and the glossary entries **Status**, **Utfall**, **Förslagstyp** and **Ämnesannotering**. The ADRs are the contract; do not re-litigate them. If an ADR, this spec and the code contradict each other, stop and report it instead of deciding on your own.

Phases A and C are independent and can run in parallel. Phase B builds on A.

## Rules that bind every phase

1. **One agent, one worktree, one branch, one PR to `main`.**
2. **Database access:** your own Neon branch, made from `production` for your phase only. **It is deleted as soon as your PR merges.** On the free plan every branch counts at roughly full size against the 0.5 GB project limit. Never connect to `production` (`br-muddy-band-b1apd9ov`). Migrations are applied to production by the human, before the merge.
3. **Never inline credentials** in code, commits, PR bodies, logs or reports.
4. **The frontend stays frozen** except where a phase explicitly unfreezes it:
   - Phase A: `frontend/src/lib/status.ts`, `frontend/src/lib/standardizedDecisions.ts`, the Status/Utfall lists in `frontend/src/lib/adminApi.ts`, and one additive line in `frontend/src/types.ts`;
   - Phase B and Phase C: the ops surface only (`FancyCatOps` and its subpages, `frontend/src/lib/adminApi.ts`, and the ops contract test).
5. **ADR 0012 applies to every `/api/admin` payload you add or change:** they are pinned by the generated fixture.

## Phase A: split Status and Utfall

- **Migration `0005`:**
  - add `decision_mappings.utfall` (nullable, CHECK against the four Utfall values);
  - narrow the Status CHECK to six values;
  - add a row CHECK that an Utfall appears only with Status `Beslut fattat`;
  - rewrite the 27 mapping rows exactly as the table in ADR 0015 says, in the same migration, so no row ever points at a value that no longer exists. Verify every row the table names exists before writing, and fail loudly if one doesn't.
- **`proposals_public`** exposes `utfall`, joined through the same `decision_mappings` row as Status.
- **The Python mirror of the rule** in `etl/transform/decision_mapping.py` resolves both values, and `test_status_matches_the_view` covers Utfall.
- **The public API** returns `utfall`. Visitor field names that exist today don't change.
- **The ops workspace endpoints** (`/api/admin/decision-mappings`) read and write `utfall`, and reject an Utfall that doesn't go with its Status. Update the fixture as ADR 0012 requires.
- **Frontend:** `statusChip()` shows the Utfall when present, else the Status. It gets four Utfall chip colours: green, light green, yellow and red. The Status set in `standardizedDecisions.ts` and `adminApi.ts` shrinks to six.
- **Exit:**
  - both test suites green;
  - the migration applied to your branch;
  - a check that every Förslag visible before is visible after, with the same or a finer label;
  - the human applies 0005 to production before the merge.

## Phase B: the ops page in three subpages, and the decision workspace

- **Subpages under `/fancy-cat-ops`**, all behind the same `ADMIN_SECRET` gate:
  - **Anslut kommun**: the Kommun list, staging and confirm, as today;
  - **Annotering**: the Ämne queue, still paused per #112, and the Phase C Förslagstyp queue;
  - **Beslutsmappning**: a Kommun picker that shows how many unmapped labels each Kommun has, and the workspace below.
- **The decision workspace for one Kommun** shows:
  - the Kommun's Tröskel;
  - every raw label, mapped and unmapped, with how many Förslag carry it, their votes against the Tröskel (how many reached it, and the median), and a few example titles;
  - a Status selector and an Utfall selector per label. The Utfall is enabled only with `Beslut fattat`.
- **Edits stay drafts** until **Granska**. The preview shows, before anything is saved:
  - how many Förslag change label;
  - how many become hidden or visible;
  - whether any Aktiva are affected.

  **Spara** applies every draft in one transaction.
- **"Behöver nytt värde".** A label that fits no existing value can be mapped to the closest one, flagged, and given a note. Flagged rows are listed so the gap becomes an issue. The page can never create a value.
- **Exit:** the draft → preview → save flow is tested end to end on your branch, including a preview that shows Förslag becoming hidden.

## Phase C: the Förslagstyp annotation queue

- **A second mode on Annotering, blind like the Ämnesannotering queue** (see `docs/specs/amne-redesign/phase-0-annotation-page.md` for the pattern):
  - title and opening text only;
  - the choices E-förslag, Synpunkt, Felanmälan and Fråga, on keys 1–4;
  - optional unsure and note;
  - skip, undo, and about 1 in 20 re-checks;
  - its own fixed order.
- **Its own table,** mirroring `amne_annotations`: one row per answer, the exact text shown, and `is_recheck` set by the server. Its label is CHECK-constrained to the four values.
- **No visitor effect,** and nothing reads it except later analysis.
- **Exit:** the same checks as the Ämne queue's Phase 0 — a blind payload, stable order, indistinguishable re-checks, and number keys scoped to the section.

## Out of scope

- Hiding, badging or filtering Förslag by Förslagstyp.
- Ämne itself (#112).
- Per-Kommun or per-operator access.
- Any change to visitor components beyond the two Phase A lib files.
