---
status: accepted
amends: ADR-0005
---

# Status and Utfall are separate axes

ADR 0005 put everything a Kommun says about a Förslag's fate onto one closed set of eight Statusar. The raw labels Kommuner actually publish carry two different facts: **where the Förslag is in the process** (`Utreds`, `Vidare för beslut`, `Arkiverat`, `Röstning avslutad`) and **what was decided** (`Genomförs delvis`, `Avslag`, `Bifall`, `Tas med i framtida planering`). Forcing both onto one axis distorts what visitors see:
- "Genomförs delvis" (45 Förslag) and "Tas med i framtida planering" (9) are shown as a full "Genomförs".
- A label that only says the matter is closed, like "Arkiverat", has to be given a Status that pretends to know the outcome.
- At least one mapping had flipped: Karlshamn's "Antaget av nämnd" (16 Förslag) was mapped to Genomförs ej, next to its "Avslaget av nämnd".

The axis is therefore split. **Status** keeps the position in the process, as a closed set of six. **Utfall** records what the Kommun decided, as a closed set of four. Utfall is optional and only allowed alongside Status *Beslut fattat*. One `decision_mappings` row still carries a raw label's whole meaning, now with both answers, because one label is one signal from the Kommun. **Visitors see one chip:** the Utfall when it's known, otherwise the Status.

## Decision table

| Question | Decision |
|---|---|
| Status values | Röstning pågår · Utredning pågår · Beslut fattat · Utreds ej, för få röster · Avvisat utan publicering · Ej längre listad |
| Utfall values | Genomförs · Genomförs delvis · Tas med i framtida planering · Genomförs ej |
| When an Utfall is allowed | Only with Status Beslut fattat; optional even then |
| Where the mapping lives | One `decision_mappings` row per `(Kommun, raw label)`, holding a Status and an optional Utfall |
| Unmapped raw labels | Unchanged from ADR 0009: no Status, so the Förslag is hidden |
| Adding a value to either set | By a product decision in code, with a migration and a colour, never from ops. The ops page can flag that a label needs a new value. |
| The visitor chip | The Utfall if present, else the Status. The two hidden Statusar still show nothing. |
| Utfall colours | Genomförs green · Genomförs delvis light green · Tas med i framtida planering yellow · Genomförs ej red. Status colours are unchanged for the four visible Statusar that remain. |

## Migration of the existing mappings

Every mapping row that targets the old *Genomförs* or *Genomförs ej* is rewritten to Status **Beslut fattat** plus the Utfall below: 21 labels in 27 rows, covering 566 Förslag. Bold marks a change in meaning, not just a move.

| Raw label | Kommuner | Förslag | Today | Utfall after |
|---|---|---|---|---|
| Genomförs delvis | goteborg, sundsvall | 45 | Genomförs | **Genomförs delvis** |
| Genomförs delvis - beslutat av nämnd | kristinehamn | 4 | Genomförs | **Genomförs delvis** |
| Tas med i framtida planering | goteborg, sundsvall | 9 | Genomförs | **Tas med i framtida planering** |
| Genomförs inte just nu men tas vidare som underlag till nämndens kommande budgetplanering | goteborg | 4 | Genomförs ej | **Tas med i framtida planering** |
| Antaget av nämnd | karlshamn | 16 | Genomförs ej | **Genomförs** (corrects a mistake) |
| Genomförs fullt ut | goteborg | 27 | Genomförs | Genomförs |
| Godkänd | falun | 8 | Genomförs | Genomförs |
| Genomförs | karlskoga, sundsvall | 5 | Genomförs | Genomförs |
| Genomförs - beslutat av nämnd | kristinehamn | 4 | Genomförs | Genomförs |
| Direkt verkställt | kungsor | 3 | Genomförs | Genomförs |
| Avslutat - Bifalles | lerum | 2 | Genomförs | Genomförs |
| Redan omhändertaget | goteborg | 2 | Genomförs | Genomförs |
| Arkiverat - Beviljat | kungsor | 1 | Genomförs | Genomförs |
| Bifall | pitea | 1 | Genomförs | Genomförs |
| Genomförs ej | goteborg, sundsvall | 225 | Genomförs ej | Genomförs ej |
| Genomförs inte | goteborg | 80 | Genomförs ej | Genomförs ej |
| Avslag | are, falun, pitea | 69 | Genomförs ej | Genomförs ej |
| Avslaget av nämnd | karlshamn | 49 | Genomförs ej | Genomförs ej |
| Genomförs ej - beslutat av nämnd | kristinehamn | 8 | Genomförs ej | Genomförs ej |
| Avslutat - Avslag | lerum | 2 | Genomförs ej | Genomförs ej |
| Arkiverat - Avslag | kungsor | 2 | Genomförs ej | Genomförs ej |

The rewrite and the narrower constraints land in one migration. No row is ever left pointing at a value that no longer exists, so no Förslag drops out of sight during the switch. Mappings to the other six Statusar don't change.

## Considered Options

- **Keep one axis and add finer Statusar** (Genomförs delvis, Tas med i framtida planering). Rejected: process and outcome stay tangled, and a process-only label still has to pretend to know the outcome.
- **Separate `status_mappings` and `utfall_mappings` tables.** Rejected: every raw label would have to be mapped twice, and "unmapped" would have two meanings.
- **Let ops add values from the browser.** Rejected: each value carries product meaning. Röstning pågår decides Aktivt, the two hidden Statusar decide visibility, and every visible value needs a colour. ADR 0005 already rejected per-Kommun vocabularies.
- **Two chips, Status and Utfall.** Rejected: once an Utfall shows, the Status chip only repeats "Beslut fattat".
- **Ship the backend first and change the chip in the frontend redesign.** Rejected: in between, visitors would see today's green and red Förslag as light-blue "Beslut fattat". The chip logic lives in two small lib files, and those are unfrozen for this change only.

## Consequences

- **ADR 0009's mechanics are unchanged.** Status and Utfall are both derived on read through the same `decision_mappings` join, so remapping still takes effect on the next read, and an unmapped label still fails closed.
- **Constraints:**
  - `decision_mappings` gains a nullable `utfall` column, checked against the four values.
  - The Status CHECK constraint narrows to six.
  - A row constraint enforces Utfall only with Beslut fattat.
- **Where the value sets live.** Besides the database, both sets are written out in `backend/api/lib/opsDecisionMappings.js`, `backend/src/etl/transform/decision_mapping.py`, `frontend/src/lib/adminApi.ts` and `frontend/src/lib/standardizedDecisions.ts`. They all change together.
  - `test_status_matches_the_view` keeps the Python copy of the rule and the SQL view in agreement, and has to cover Utfall too.
- **The frontend freeze** is lifted for `frontend/src/lib/status.ts` and `frontend/src/lib/standardizedDecisions.ts`, plus the Status/Utfall lists in `frontend/src/lib/adminApi.ts` and one additive line in `frontend/src/types.ts`, which mirror the value sets (spec rule 4). `statusChip()` prefers the Utfall; no component changes.
- **The visitor API gains one additive field, `utfall`,** on every Förslag `GET /api/proposals` returns (`null` when there is none). This amends the rule that the visitor API contract does not change (`docs/specs/neon-migration/README.md` rule 5) and the matching sentence in ADR 0012. No existing field is renamed or reshaped.
- **"Beslut fattat" narrows.** It now means "a decision exists, and what it was is unknown to Mitt Förslag", which is exactly the case where a raw label names no outcome.
- **The ops decision workspace** (the ops-page spec, Phase B) offers Status and Utfall side by side, and flags a label that needs a new value instead of creating one.
