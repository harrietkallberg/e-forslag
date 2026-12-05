# ADR-0008: Each Kommun's Förslag live in their own file

**Decision:** Förslag MUST be stored as one JSON file per Kommun, `data/forslag/<kommun-id>.json`, beside `data/kommuner.json`; they MUST NOT be stored in one shared file.

**Reason:** One `forslag.json` for every Kommun was weighed and lost. A Kommun whose fetch fails keeps its last data (ADR-0005), which with one file per Kommun means leaving its file untouched; the nightly diff reads Kommun by Kommun; and no single file grows towards the full 8 MB.

**Consequence:** The fetch writes only the files of Kommuner it fetched successfully. Adding a Kommun adds a file and removing one deletes it. The build step reads every file under `data/forslag/` to make the derived files (ADR-0007).

**Date:** 2026-12-05
