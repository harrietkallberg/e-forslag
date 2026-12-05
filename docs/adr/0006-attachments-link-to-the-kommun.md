# ADR-0006: Attachments link to the Kommun's own files

**Decision:** A Förslag's attachments MUST be stored as links to the Kommun's own files; the project MUST NOT keep copies of them.

**Reason:** Copying the files into the repo, as the old system copied them into Neon's storage, was weighed and lost. Attachments are side material for statistics and search, and copies would make the repo grow with every file. Some links will break, mostly on Förslag that are Ej längre listad; that is accepted.

**Consequence:** The seed from Neon drops its storage links and keeps only the Kommun's own. A broken attachment link is not a bug. Copying files for a chosen set of Förslag later needs its own decision.

**Date:** 2026-12-05
