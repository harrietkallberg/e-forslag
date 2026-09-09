# Reconcile Förslag that left the Kommun's active feed

A Förslag that disappears from a Kommun's open list must not stay Aktivt on Mitt Förslag, even when it never appears archived (abandoned). After a successful active-feed sync we keep the row as Avslutat, retain or backfill Röstlänk, and stamp true orphans with `raw_decision` sentinel `Ej längre listad` when empty. If leftover Status is **Röstning pågår** or empty, set Status to **Ej längre listad** so the row cannot stay Aktivt (ADR 0005); if leftover Status is already some other value, keep it. The orphan patch never writes `progress_num`. Visitor listing of **Ej längre listad** is omitted (ADR 0005). Active-feed failure fails that Kommun's sync so an outage cannot mass-Avslutade; archived-feed failure still deactivates leftovers but skips the orphan stamp; when archived URL is intentionally absent, orphan stamp is allowed. Does not change Lämnalänk derivation (ADR 0001).

## Amended by ADR 0008 — the sentinel is gone, the determination is a timestamp

Two of the writes above no longer happen, and the table below should be read through this
note. ADR 0008 moves derived data into `proposal_enrichment`, where delisting becomes
`delisted_at`:

- **`standardized_decision` is not written.** ADR 0008 already records this: it is not a
  column any more, and `proposals_public` resolves *Ej längre listad* from `delisted_at`.
- **The `raw_decision` sentinel is not written either.** It existed because there was
  nowhere else to record the determination; there is now. ADR 0008 makes `raw_decision`
  source-owned — it mirrors what the Kommun published, and no Kommun published
  `Ej längre listad`. Writing it also made the determination self-sealing: a Kommun with no
  `decision_mappings` row for the sentinel would find its own delisted Förslag carrying an
  unmapped label on the next run, so reconcile could never revise itself.
- **The rule that survives unchanged is the important one.** "Leftover Status empty or
  Röstning pågår → delist; leftover Status already other → keep it" is now expressed by
  *whether* `delisted_at` is set, and it has to live in the write, because a later read
  cannot recover it: an operator mapping the Kommun's raw label months afterwards would
  otherwise republish a Förslag reconcile had taken down. Reconcile also declines when the
  leftover Status cannot be *read* — a raw label nobody has mapped is not the same as no
  label (ADR 0009), and delisting on the strength of one would outlive the very mapping
  that would have explained it.
- **The determination is maintained, not written once.** It is cleared on positive
  evidence of return — the Förslag reappearing in either feed — because nothing else can
  clear it. `last_seen_in_active_feed_at` records the evidence behind it.

Förslag migrated from Supabase keep the sentinel they arrived with;
`migration.supabase_to_neon.delisted_at_for` read it once, on the way in, and nothing
reads it forward.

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
