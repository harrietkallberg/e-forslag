# ADR-0002: Show each Etikett verbatim

**Decision:** The page MUST show and count each Förslag's Etikett exactly as the Kommun wrote it, and MUST NOT map Etiketter onto a shared vocabulary.

**Reason:** A set of seven rule-based buckets (för få röster, genomförs, avvisat, …) was weighed and lost. It would hide real differences, such as an archive name ("Tidigare inlämnade förslag") being sorted with a rejection ("Avvisat utan publicering"), and the knowledge to sort the rest isn't there. A vocabulary is to be found later by exploring the Etiketter, not decided upfront.

**Consequence:** Statistics group by Etikett text per Kommun. A future vocabulary is added beside the Etikett, never in place of it, and gets its own record.

**Date:** 2026-12-05
