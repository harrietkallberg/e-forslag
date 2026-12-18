# ADR-0013: The statistics page shows our readings beside the Etikett, named as ours

**Decision:** The statistics page MAY count Förslag by our reading of their Etikett and by our Genomförbarhet, Gäller and Nyckelord, but every such figure MUST say the reading is ours, and wherever an Etikett is shown it MUST be the Kommun's verbatim text, with our reading beside it, never in its place.

- Each Förslag is counted in one outcome group, read off its Möjliga Tillstånd after the votes narrow them (#141): Beviljat, Beviljat delvis, Avslag, Under beredning, Stoppat före beslut, or one of four groups that say what is not known: Vidare, okänt om avgjort; Beslutat, okänt utfall; Ingen etikett; Övrigt oklart. Not knowing is never folded into a known outcome; the page states the range it opens, such as the share granted being anywhere from the sure ones to the sure ones plus every unclear one.
- Each Etikett is read as the Tillstånd it leaves open, named in the page's words (`fetch/build_stats.py: reading`). `labels.html` lists every Etikett verbatim with that reading and our note.
- Genomförbarhet, Gäller and Nyckelord are counted as graded by Claude Opus 5.5, with the method and the sample review on the page `metod.html`. Only Nyckelord merges marked reviewed are applied.
- Our readings and grades are read at build time from `docs/research/` (ADR-0012) and written into `site/stats.json` (ADR-0007), never into `data/` or the private dataset (ADR-0014).

**Reason:** ADR-0002 left room for a vocabulary added beside the Etikett, with its own record; this is it. Showing only verbatim Etiketter was weighed and lost: with about a hundred Etiketter across some fifty Kommuner, no figure could say how many Förslag were granted, and the page's point (that the Etiketter don't say) could not be shown. Counting the notebook's ranges for every figure was weighed and lost for the page: a range per bar is hard to read, while groups that name what is unknown keep the same honesty and still let the reader compare.

**Consequence:** A new Etikett counts as Övrigt oklart until a row for it is added to `label-states.csv`. A change to a reading or a grade changes the page at the next build, with no code change. The groups and readings are defined once, in `fetch/build_stats.py`, which repeats the few rules it needs from the notebook's `stats.py` (#141); a change to those rules there must be made in both.

**Date:** 2026-12-11
