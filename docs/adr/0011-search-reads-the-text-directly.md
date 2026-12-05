# ADR-0011: Search reads the text directly, with no index library

**Decision:** The search page MUST search a single file of every Förslag's text, built at deploy by Python with only the standard library, by matching each query word, after Snowball Swedish stemming, as a substring of title, body and Kommun name. It MUST NOT use a search index library such as MiniSearch, Lunr, FlexSearch or Pagefind.

**Reason:** An index library and a hand-built index were weighed and lost (`docs/research/0125-search-on-a-static-page.md`). All of them match only the start of a word, so they miss the last part of a Swedish compound ("rastgård" in "hundrastgården"). The MiniSearch index was bigger than the text it indexes (1.8 vs 1.3 MB gzipped). Building any library's index would also bring Node into a Python deploy (ADR-0009).

**Consequence:** The only third-party code is the Snowball Swedish stemmer, vendored as one file (PCR-0001). Only the query is stemmed, never the data. Results rank title hits first and never by Etikett or votes. The page downloads about 1.4 MB gzipped before the first search. Whether to split that into short fields and bodies is left to the search page ticket, measured on the real data and a real phone.

**Date:** 2026-12-05
