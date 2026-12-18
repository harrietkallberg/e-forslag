# ADR-0012: Our own judgements of Förslag stay out of data/

**Decision:** Judgements this project makes about Förslag, such as a grouping of Etiketter or a Genomförbarhet grade, MUST NOT be written under `data/`; they MUST live beside the research or code that makes them.

**Reason:** Storing them in `data/` next to the fetched Förslag was weighed and lost. `data/`, the private dataset (ADR-0014), has one writer, the nightly fetch, and holds what the Kommuner publish; mixing in our own judgements would give it a second writer and blur what came from a Kommun with what we concluded.

**Consequence:** The Etikett grouping and the Genomförbarhet grades for #136 live under `docs/research/`. If one of them reaches the page, the build reads it from there, and its own record says how it is shown beside the Kommun's data (ADR-0002). The nightly export copies them from there into the public dataset, beside the Förslag but never into `data/`.

**Date:** 2026-12-05
