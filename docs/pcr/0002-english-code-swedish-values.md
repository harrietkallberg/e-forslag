# PCR-0002: Code and column names are English; values stay Swedish

**Decision:** Names in code MUST be English: variables, functions, classes, modules, files and folders the code reads or writes, CSV and JSON column or field names, DataFrame columns, and command-line commands and options. Values MUST stay as written: Etikett texts, our own category values (`klart`, `för få röster`, `stoppad:röster`), notes, prompts, messages to the user, and anything shown on the page. A term from `CONTEXT.md` takes the code name listed beside it there, and only that name.

**Reason:** Swedish names in code were weighed and lost. They were hard to read for anyone switching between the code and its English prose, and short Swedish words made poor names (`lage`, `skal`, `möjliga_etikett`). Translating each term once, in the glossary, keeps code and glossary checkable against each other without mixing languages in names.

**Consequence:** The stored format under `data/` keeps its Swedish keys (`etikett`, `troskel`, `ej_langre_listad`) and file names (`kommuner.json`, `forslag/`), because the nightly fetch, the page and every Förslag file share it. Code that reads `data/` translates the keys to English names once, where it loads them. `fetch/` and `site/` still use `kommun` and `forslag` in names; they move to English in a change of their own.

**Date:** 2026-12-06
