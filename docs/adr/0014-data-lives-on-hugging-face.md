# ADR-0014: Data lives in two Hugging Face datasets, not in the repo

Replaces ADR-0001.

**Decision:** The fetched Förslag and everything else the fetch writes MUST be stored in a private Hugging Face dataset, the working copy the nightly fetch downloads into `data/`, fetches into and uploads back. A public dataset MUST be exported from it each night, without links, with the body of every Ej längre listad Förslag left out and with email addresses, phone numbers and personnummer masked. `data/` MUST NOT be committed; the project MUST still not depend on a database or an API at runtime.

**Reason:** Committing `data/` (ADR-0001) put the Förslag, personal details in their texts included, in a public repo and its history, with no way to keep a removed Förslag's text out of the copy everyone can clone. A private working copy keeps the fetch's cache and history out of view, while the public dataset gives others the material in a form we chose. Keeping `data/` in the repo and only publishing a masked copy was weighed and lost: the repo would still publish the unmasked texts. A database was weighed and lost again, for the reasons ADR-0001 gives. Hugging Face won over a private repo or a storage bucket because the public copy, with its card and versions, comes with it.

**Consequence:** The nightly workflow needs one secret, `HF_TOKEN`, with write access to both datasets, and stops before the fetch if the download fails, since a fetch from an empty `data/` would lose the Ej längre listad Förslag (ADR-0004) and the last data of failed Kommuner (ADR-0005). Developers and the test workflow download `data/` with `python fetch/hf_datasets.py download`. A night's change is a commit on the private dataset instead of a diff in git; the stable format (ADR-0010) still keeps quiet nights from making one. Editing `data/` by hand, such as adding a Kommun to `kommuner.json`, means downloading, editing and uploading right away, outside the nightly run. Our readings stay in `docs/research/` (ADR-0012), edited through PRs, and the export copies them into the public dataset. The page still reads only the static files the deploy builds.

**Date:** 2026-12-18
