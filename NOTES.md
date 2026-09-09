# Notes

## How Harriet works

- Directs agent work at a high level and reviews it hard. Asks "what did you not do?" and
  "should we write an ADR for that?" — she thinks in decisions and their records, so
  lessons should connect mechanism back to the ADR that chose it.
- Caught real problems herself during the migration by asking the right question at the
  right time (the Göteborg API key, the frontend/backend alignment). Do not condescend.
- Prefers being told the honest state, including what is broken or unverified.

## Teaching preferences

- Ground every claim in a file and line in this repo. She will check.
- Lead with the thing that changed, then why, then how to verify it herself.

## Open threads that may become lessons

- The `sync_runs` table and how to read a failed daily sync.
- Why `delisted_at` is "a maintained determination, not an absence", and the republish
  hole that idea closed.
- The two-implementations-of-Status tripwire, and why duplication was accepted there.
- What the ops stage/confirm split protects against.
