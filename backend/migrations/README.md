# Migrations

## `neon/` — authoritative

`neon/` is the schema. It is applied to Neon, in filename order, by

```
python -m migration.apply_schema          # or: apply-neon-schema
```

which reads `DATABASE_URL_UNPOOLED` from `.env.local` (a **direct**, non-pooled
connection — pooled connections run through PgBouncer in transaction mode and
are the wrong tool for DDL), applies each file inside one transaction, and
records it in `schema_migrations`. Re-running it is a no-op.

Numbering is four digits (`0001_`, `0002_`, …) and the runner refuses to start
if two files share a number, so the collision the legacy series has — two files
numbered `007` — cannot recur.

`0001_initial_schema.sql` is the whole database, not a port of the eleven files
below. It is written in the ownership shape of ADR 0008, with Status computed on
read per ADR 0009.

## `supabase-legacy/` — historical, never applied again

The Supabase migration series. Kept for provenance and inert: nothing applies it,
and it cannot build a working database anyway — `004`, `006`, `007` and `010`
`ALTER TABLE proposals`, and no migration ever creates that table. It also drifted
from production in both directions:

| Legacy series | Production | Resolution in `neon/0001` |
|---|---|---|
| `liked_proposals`, `user_proposals` (001) | never existed (404) | dropped |
| `decision_mappings.raw_label` / `category` (003) | `raw_decision` / `standardized_decision` | defined once, with the names the code uses |
| `decision_mappings.progress_num` (003) | present | dropped entirely (ADR 0009) |
| two files numbered `007` | — | four-digit numbering, uniqueness enforced by the runner |
| `has_embedding(proposals)` (007) | present | dropped — it existed only for PostgREST (ADR 0007) |
| `apply_ops_decision_mapping()` (008) | present | dropped — Status is a join (ADR 0009) |
| — | `proposals.updated_at` | kept, and now maintained by a trigger |
| — | `municipalities.missing_decision_map` | kept — `check_decision_mappings` writes it |
| RLS + `service_role` grants | — | dropped; Neon has no anon role and the Node API is the only door (ADR 0007) |
