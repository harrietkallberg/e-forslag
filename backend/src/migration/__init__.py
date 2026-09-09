"""Schema application and the one-off Supabase → Neon data migration.

Separate from `etl` on purpose: `etl` is the daily pipeline, this package is the
move. Once Supabase is decommissioned, `supabase_to_neon` can go; `apply_schema`
stays, because it is how the database is built from source.
"""
