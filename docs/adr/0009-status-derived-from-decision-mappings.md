# Status is derived from decision_mappings, and unmapped labels fail closed

`standardized_decision` and `progress_num` are no longer stored on Förslag. A Förslag keeps only the Kommun's `raw_decision`, and `proposals_public` joins `decision_mappings` on `(municipality_safe_name, raw_decision)` to produce Status — so a mapping is defined in exactly one row that an operator can change on demand, and every Förslag reflects the change on the next read. An unmapped `raw_decision` resolves to no Status and the Förslag is **omitted from visitor surfaces**; a NULL `raw_decision` (the Kommun has said nothing yet) stays visible, which is the 329 currently-active Förslag. Today these two cases are conflated: all 143 Förslag with no Status carry a raw label we never mapped — `Arkiverad - Bereds ej`, `Beslutad`, `Avvisat` and seven others — and they are shown to visitors with no Status chip.

## Consequences

- `apply_ops_decision_mapping` (migration `008_apply_ops_decision_mapping.sql`) is deleted; there is nothing left to reapply.
- The failure direction reverses. Previously a mistyped or deleted mapping left stale values in place; now it hides Förslag. That is the correct direction for ADR 0005, whose *Avvisat utan publicering* and *Ej längre listad* must never reach a visitor, but it means an operator edit can remove content.
- **`decision_mappings` becomes load-bearing.** It no longer only styles Förslag, it decides whether they exist for visitors: losing the table hides 5,847 of 7,578 rows. It is also the only data in the system that cannot be re-scraped, since every row is a human judgment. Neon's free plan retains 6 hours of history, so the mapping and municipality-URL exports move from an unrun manual script writing into gitignored `backend/data/` to a scheduled CI job committing to a tracked path — an off-platform copy that survives losing the Neon account, and a diffable audit trail of mapping changes.
- `check_decision_mappings` must escalate from a warning to a failure, because an unmapped label is now an outage for those rows rather than a cosmetic gap.

## Considered Options

- **Keep a maintained `standardized_decision` column** — rejected: recreates the two-sources-of-truth problem, with the mapping authoritative in one place and copied to 7,578 others.
- **Keep today's fail-open** — rejected: carries the existing bug forward and gets sharper under a join, where a mistyped mapping edit instantly publishes whatever it unmapped.
- **Show unmapped Förslag with an "Okänd status" chip** — rejected: still publishes Förslag whose real Status may be one ADR 0005 forbids showing, and puts our data-quality gap on the visitor's screen.
