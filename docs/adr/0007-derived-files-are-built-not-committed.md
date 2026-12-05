# ADR-0007: Derived files are built at deploy, not committed

**Decision:** Only `data/` MUST be committed; the search index, `stats.json` and anything else computed from `data/` MUST be built by the deploy step and published to GitHub Pages without being committed.

**Reason:** Serving a folder from `main` with Pages' deploy-from-branch was weighed and lost. It can serve only the repo root or `/docs`, which holds the records, and it would force the derived files into git, where every night's statistics would rewrite them and bury the real changes in `data/`.

**Consequence:** The nightly workflow commits `data/`, then builds and deploys `site/` with the derived files through the Pages action. A derived file that ends up in git is a mistake. The page can't be viewed from a plain checkout without running the build step first.

**Date:** 2026-12-05
