# ADR-0010: A night with no changes leaves the Förslag files unchanged

**Decision:** The fetch MUST NOT write a value into a Förslag file that changes every night on its own, such as a fetch or last-seen date; Senast hämtad MUST be kept in `data/kommuner.json`.

**Reason:** Stamping every listed Förslag with today's last-seen date, and keeping Senast hämtad in each Kommun's file, was weighed and lost. It would rewrite every successfully fetched file every night and bury the real changes that ADR-0001 commits the data to show.

**Consequence:** A Förslag carries a last-seen date only once it is Ej längre listad, set to the Kommun's previous Senast hämtad, the last successful fetch that still listed it. A quiet night's diff is one Senast hämtad line per Kommun in `data/kommuner.json`.

**Date:** 2026-12-05
