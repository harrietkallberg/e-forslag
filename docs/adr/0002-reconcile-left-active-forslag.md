# Reconcile Förslag that left the Kommun's active feed

A Förslag that disappears from a Kommun's open list must not stay Aktivt on Mitt Förslag, even when it never appears archived (abandoned). After a successful active-feed sync we keep the row as Avslutat, retain or backfill Röstlänk, and stamp true orphans with `raw_decision` sentinel `Ej längre listad` when empty. If leftover Status is **Röstning pågår** or empty, set Status to **Ej längre listad** so the row cannot stay Aktivt (ADR 0005); if leftover Status is already some other value, keep it. The orphan patch never writes `progress_num`. Visitor listing of **Ej längre listad** is omitted (ADR 0005). Active-feed failure fails that Kommun's sync so an outage cannot mass-Avslutade; archived-feed failure still deactivates leftovers but skips the orphan stamp; when archived URL is intentionally absent, orphan stamp is allowed. Does not change Lämnalänk derivation (ADR 0001).

## Decision table

| Situation | Choice |
|---|---|
| Not in this run's active feed | Must not stay Aktivt; keep the row (Avslutat). Visitor listing follows ADR 0005 |
| Röstlänk on Avslutade | Keep / backfill show URL (same field) |
| Orphan (in neither active nor archived nor payload) | Sentinel `raw_decision=Ej längre listad` when empty; never write `progress_num` |
| Orphan leftover Status empty or Röstning pågår | Set Status to Ej längre listad (so it cannot stay Aktivt) |
| Orphan leftover Status already other | Deactivate + optional sentinel; keep existing Status |
| Active fetch fails | Fail Kommun sync; no deactivate / no orphan stamp |
| Archived fetch fails | Still deactivate not-in-active; skip orphan Status/sentinel |
| Archived URL absent | Orphan stamp allowed |

## Considered Options

- **Delete leftovers** — rejected: the row must remain for sync identity (and for visible Avslutade, Omföreslå).
- **Only deactivate when missing from active∪archived** — rejected: left-active alone is already Avslutat in the glossary.
- **Hard-fail on archived fetch too** — rejected: false Aktiva is worse than deferring the orphan stamp.
- **Show orphans as ordinary Avslutade / withhold Ej längre listad from the glossary** — superseded by ADR 0005: it is a Status; the Förslag is omitted from visitor surfaces.
- **Hardcode orphan as Avslag** — rejected: use `decision_mappings` like other Status values.
- **Strip Röstlänk on Avslutade** — rejected: the matter page remains the Röstlänk; Omföreslå is primary, not exclusive, for visible Avslutade.
