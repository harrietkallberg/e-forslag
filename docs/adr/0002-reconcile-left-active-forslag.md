# Reconcile Förslag that left the Kommun's active feed

A Förslag that disappears from a Kommun's open list must not stay Aktivt on Mitt Förslag, even when it never appears archived (abandoned). After a successful active-feed sync we keep the row as Avslutat, retain or backfill Röstlänk for Omföreslå, and stamp true orphans with internal `raw_decision` sentinel `Ej längre listad` when empty — not a visitor badge and not a new glossary term unless mapped in `decision_mappings`. Active-feed failure fails that Kommun's sync so an outage cannot mass-Avslutade; archived-feed failure still deactivates leftovers but skips the orphan stamp; when archived URL is intentionally absent, orphan stamp is allowed. Orphan status fallback (`standardized_decision`, `progress_num`) comes from `decision_mappings` like any other raw label; leftover status from a prior listing is preserved. Does not change Lämnalänk derivation (ADR 0001).

## Decision table

| Situation | Choice |
|---|---|
| Not in this run's active feed | Must not stay Aktivt; keep the row (Avslutat / Omföreslå) |
| Röstlänk on Avslutade | Keep / backfill show URL (same field) |
| Orphan (in neither active nor archived nor payload) | Sentinel `raw_decision=Ej längre listad` when empty; status fallback via `decision_mappings` only when no leftover |
| Orphan with leftover status | Deactivate + optional sentinel; keep existing `standardized_decision` / `progress_num` |
| Active fetch fails | Fail Kommun sync; no deactivate / no orphan stamp |
| Archived fetch fails | Still deactivate not-in-active; skip orphan Status/sentinel |
| Archived URL absent | Orphan stamp allowed |

## Considered Options

- **Delete leftovers** — rejected: Avslutade and Omföreslå need the row.
- **Only deactivate when missing from active∪archived** — rejected: left-active alone is already Avslutat in the glossary.
- **Hard-fail on archived fetch too** — rejected: false Aktiva is worse than deferring the orphan stamp.
- **New glossary term / visitor badge for orphans** — rejected: normal Avslutade; sentinel stays internal unless mapped.
- **Hardcode orphan as Avslag / progress_num=4** — rejected: use `decision_mappings` like other statuses.
- **Strip Röstlänk on Avslutade** — rejected: the matter page remains the Röstlänk; Omföreslå is primary, not exclusive.
