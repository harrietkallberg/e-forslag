# ADR-0003: Every Kommun in kommuner.json is fetched and shown

**Decision:** Every Kommun in `data/kommuner.json` MUST be fetched and shown; there MUST NOT be a flag or state that keeps a listed Kommun hidden.

**Reason:** A visibility flag was weighed and lost. It is a staging flow in miniature, and the old project's staging and confirmation flow was a large part of what made it heavy. With the data committed, a broken new Kommun shows up in the nightly diff and is fixed or removed by editing the file.

**Consequence:** Adding a Kommun is adding its entry; removing one is deleting it. Anything that wants a Kommun hidden takes it out of the file.

**Date:** 2026-12-05
