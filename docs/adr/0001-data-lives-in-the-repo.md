# ADR-0001: Data lives in the repo, not in a database

Replaced by ADR-0014: `data/` is no longer committed; it lives in a private Hugging Face dataset.

**Decision:** The fetched Förslag MUST be stored as JSON files under `data/`, committed by the nightly workflow; the project MUST NOT depend on a database or an API at runtime.

**Reason:** The data is small (8,123 Förslag, about 8 MB) and has one writer, the nightly fetch, so a database adds nothing a file can't do. Neon was weighed and lost: it needed an API, secrets and storage limits, and the last sync to it silently stopped. Committed files also give history, a cache for the next fetch, and a readable diff of each night's changes for free.

**Consequence:** The page reads static files only. Anything that needs writes from visitors needs a separate decision. The JSON must be written in a stable order and format, or every night's diff becomes a full rewrite.

**Date:** 2026-12-05
