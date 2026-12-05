# PCR-0001: The page is plain HTML, CSS and JavaScript with no build step

**Decision:** The page MUST be plain HTML, CSS and JavaScript served as-is from GitHub Pages, with no framework, bundler or package manager.

**Reason:** Keeping React + Vite and the search page already built in it was weighed and lost. A search box, statistics and a few filters don't need a framework, and a build step brings dependencies to keep up to date for nothing a visitor sees.

**Consequence:** No `package.json` for the page. A third-party script, if one is ever needed, is vendored as a single file. Anything heavy is computed by the nightly fetch into JSON, not in the browser.

**Date:** 2026-12-05
