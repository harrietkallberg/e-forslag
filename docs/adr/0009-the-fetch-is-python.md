# ADR-0009: The nightly fetch is written in Python and keeps the existing extractors

**Decision:** The nightly fetch MUST be written in Python, reusing the standard-provider and Göteborg extractors from the old backend; it MUST NOT be rewritten in JavaScript to match the page.

**Reason:** A rewrite in JavaScript, so the repo has one language, was weighed and lost. The extractors hold what was learned about each Kommun's site, and porting them risks losing that for no gain a visitor sees. PCR-0001 binds only the page, not the fetch.

**Consequence:** The repo keeps a Python package for the fetch, separate from the page under `site/`, with its own dependencies. Everything in the old backend that only served Neon, storage or embeddings is dropped, not ported.

**Date:** 2026-12-05
