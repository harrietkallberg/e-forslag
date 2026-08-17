# Staged connect for Anslutna kommuner

When an operator connects a Kommun on `/fancy-cat-ops`, Mitt Förslag persists standard-provider feed URLs immediately but leaves the Kommun non-Ansluten (`in_system=false`) until a one-Kommun sync succeeds. URLs survive sync failure so the operator can fix feeds or retry without re-entering data; a successful sync on a staged Kommun flips it Ansluten. The same rule applies when an operator replaces feeds on an already-Ansluten Kommun: failed sync keeps the new URLs and takes the Kommun off Ansluten until a later sync succeeds. Scheduled national sync continues to require `in_system=true` — staged kommuner are synced only via ops connect (or manual workflow dispatch with `SYNC_FORCE_IN_SYSTEM`). Ops connect (`SYNC_FORCE_IN_SYSTEM`) fails hard on archived-feed or proposal-detail fetch errors so a partial sync cannot flip Ansluten; scheduled sync still softens those failures.

## Considered Options

- **Flip Ansluten before sync** — rejected: visitor surfaces would list a Kommun with no (or broken) Förslag.
- **Discard URLs on sync failure** — rejected: forces redundant data entry and hides the staged state.
- **Include staged kommuner in nightly sync** — rejected: broken feeds would fail the whole job or sync empty kommuner prematurely.
