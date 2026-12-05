# ADR-0004: Keep Förslag that leave the feeds

**Decision:** When a Kommun's feeds stop listing a Förslag, the fetch MUST keep it in `data/` and mark it Ej längre listad with the date it was last seen; it MUST NOT delete it.

**Reason:** Mirroring the feeds exactly, so that what the Kommun stops listing disappears from the page, was weighed and lost. Keeping history is a main reason the data is committed, and that a Kommun removed a Förslag is information in itself.

**Consequence:** The page shows Förslag the Kommun no longer lists, marked as such. The fetch marks a Förslag Ej längre listad only when the Kommun's feeds loaded and still list other Förslag: a feed that fails, or one that suddenly returns nothing, counts as a failed fetch (ADR-0005), or one bad night marks a whole Kommun Ej längre listad.

**Date:** 2026-12-05
