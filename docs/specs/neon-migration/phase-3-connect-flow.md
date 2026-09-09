# Phase 3 — Connect flow: stage/confirm split and the Tröskel estimator

**Depends on Phase 1 (merged into your base). Independent of Phase 2.**
Read ADR 0010 (which amends ADR 0006) before planning.

## Part 1 — replace `inferVotingThreshold`

The current rule requires the highest failed vote count and the lowest passed count to
be exactly adjacent and divisible by five. It succeeds for **zero of 53 Kommuner** — a
single anomalous approval poisons it (Norrköping's *Beslut fattat* Förslag at 6 votes).

Replace it with the outlier-tolerant estimate ADR 0010 settles on:

> For each Kommun, among the values divisible by 5 that some Förslag of that Kommun
> actually reached (`votes - votes % 5` over its history), choose the smallest that
> minimises `(failed with votes >= T) + (passed with votes < T)`, reporting the share of
> Förslag it agrees with as confidence.

**The candidate set is attested values, not every multiple of five. This wording was
corrected on 2026-09-09** — see ADR 0010's *Amendments*. The scoring function is flat
between neighbouring vote counts, so whole runs of multiples tie and the smallest of the
run wins. Considering *every* multiple therefore answers **195** for Göteborg (highest
failure 193, lowest success 200) and **120** for Motala, at identical agreement to 200
and 140 — and neither 195 nor 120 is a value any Kommun ever published. Restricting to
attested values returns Göteborg's published 200, which is the external check below.

**This estimator is already validated. Use `/tdd` — you have expected output to test
against before you write it:**

```
goteborg-1480   200  98.2%     bollnas-2183     25  99.5%
gavle-2180       50  95.7%     ostersund-2380   25  97.5%
hudiksvall-2184  35  96.8%     motala-583      140  88.0%
```

49 of 53 Kommuner get a candidate (the current rule gets 0). Göteborg's 200 matches
Göteborgsförslaget's published threshold — that is the external check that the estimator
is right, not just self-consistent.

**The agreement share is a signal, not decoration.** Bollnäs at 99.5% can be accepted on
sight; Motala at 88% means go read the Kommun's own page. A weak score usually means the
Kommun *changed* its Tröskel during the period — the ops surface should say that, rather
than implying the estimate is wrong.

## Part 2 — split `connectKommun` into stage and confirm

Today `connectKommun` does exactly the wrong thing: it flips Ansluten first, then saves
an inferred Tröskel nobody approved. A Tröskel is **never** treated as confirmed just
because we computed it.

ADR 0006's staged connect still holds — persist feed URLs and sync before flipping
Ansluten — but connect becomes **two requests, because HTTP cannot wait for a human**:

- **stage** — syncs **without publishing anything new**, and **returns the estimate
  without saving it**. It never makes a Kommun Ansluten, and it un-makes one only where
  ADR 0006 says to: on a *failed* sync. A Kommun that was already Ansluten and whose
  restaging syncs cleanly stays Ansluten throughout.
- **confirm** — saves the Tröskel as *manually verified* and flips Ansluten.

A staged Kommun's Förslag stay in the database while it is staged. When a staging expires
unconfirmed, what happens depends on what the Kommun was before it: one that was **never
Ansluten** is discarded and its Förslag deleted; one that was **already Ansluten** is
reverted to Ansluten with its Förslag intact (corrected 2026-09-09 — see ADR 0010's
*Amendments*; the earlier "always deleted" rule would have emptied a live Kommun a
fortnight after an operator edited its feed URL). The ops surface shows **staging age**, so an
abandoned attempt is visible rather than indistinguishable from a deliberate one.

## Deliberately not yours

- **The per-Kommun mapping view.** The user intends one — a municipal employee dragging
  their own raw labels onto the national Status set. **Do not build it, but do not
  foreclose it.** Remapping must take effect on read (ADR 0009 already gives this).
- **The auth seam.** Today one shared `ADMIN_SECRET` gates every ops route and cannot
  express "a Mark employee may edit Mark only". The eventual editor is not the
  single-secret operator this codebase assumes. **Leave that seam alone rather than
  deepening it — in particular, do not add more surfaces behind the same shared secret
  than already exist.**

## Done when

The estimator reproduces all six validated values and reports 49/53 coverage; stage and
confirm are separate requests with the ordering above; staging age and expiry are
handled; tests (written first) and typecheck pass.

## Notes from wave 1

- **`inferVotingThreshold.js`'s `OMITTED_STATUSES` set is now dead** — it duplicates what
  `proposals_public` already enforces. Phase 1a deliberately left it for you to delete
  with full context rather than strip it out under a mechanical-swap brief.
- Its rows now come from `proposals_public`, so the data reaching your estimator is
  already visitor-filtered. Decide deliberately whether the estimator should see the
  hidden rows too — a Tröskel is estimated from a Kommun's *history*, and 398 rows
  (376 *Avvisat utan publicering* + 22 *Ej längre listad*) are not in that view. State
  which population you estimate from and why.
