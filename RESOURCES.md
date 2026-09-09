# Mitt Förslag backend — Resources

The primary text for this course is **this repository**. External resources are here only
where the repo assumes knowledge it does not itself explain.

## Knowledge — in this repo (highest trust, because they are yours)

- [`CONTEXT.md`](./CONTEXT.md)
  The ubiquitous language. Use for: what a term *means* in the product, and the `_Avoid_`
  lists that make review findings make sense.
- [`docs/adr/`](./docs/adr/) — twelve decision records, 0001–0012.
  Use for: why the code is shaped the way it is. 0002, 0007 and 0010 carry dated
  amendments recording where the original decision was wrong — read those closely; they
  are the most honest documents in the repo.
- [`docs/specs/neon-migration/README.md`](./docs/specs/neon-migration/README.md)
  Use for: the constraints wave 1 imposed on everything after it, and the
  "Resolved — do not re-open" list.
- [`docs/specs/neon-migration/adr-0007-reingest-diff.md`](./docs/specs/neon-migration/adr-0007-reingest-diff.md)
  The re-ingest census, 53 of 53 Kommuner. Use for: what the feeds actually serve versus
  what the migration holds, and the evidence that Supabase can be switched off.
- [`backend/migrations/neon/0001_initial_schema.sql`](./backend/migrations/neon/0001_initial_schema.sql)
  Use for: the schema as source of truth. The column comments are unusually good — the
  one on `delisted_at` explains a rule that exists nowhere else in prose.

## Knowledge — external

- [PostgreSQL: CREATE VIEW](https://www.postgresql.org/docs/current/sql-createview.html)
  Use for: what a view can and cannot do — in particular that it is recomputed per query,
  which is the whole basis of Lesson 1.
- [Neon docs: branching](https://neon.com/docs/introduction/branching)
  Use for: understanding why every agent got its own database, and what the
  `production` branch guard is protecting.
- [Martin Fowler, _Refactoring_ — the smell catalogue](https://refactoring.com/catalog/)
  Use for: the vocabulary the Standards review axis uses. Reading the catalogue once makes
  every future review report legible at a glance.

## Wisdom (Communities)

Not yet established. Worth considering when the mission moves from *understanding* to
*deciding* — the questions this codebase raises next (how much duplication a cross-language
seam justifies, when a contract test earns its keep) are the kind that benefit from
practitioners who have made the call before.

- [r/ExperiencedDevs](https://reddit.com/r/ExperiencedDevs) — moderated against
  career-advice noise; reasonable for architecture-decision critique.

## Gaps

- **Nothing good found yet on directing agent-written codebases** — specifically, on
  reviewing code you did not write and cannot fully hold in your head. This is the actual
  subject of the mission and the literature is thin. Worth searching again periodically.
- No resource yet on Swedish municipal e-förslag systems as a domain. Harriet is the
  expert; this gap is fine and may never close.
