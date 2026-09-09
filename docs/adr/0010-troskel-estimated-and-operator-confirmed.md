# Tröskel is estimated from history and confirmed by an operator

Mitt Förslag estimates a Kommun's Tröskel from its archived Förslag and presents it to an operator, who accepts or overrides it before it is trusted; a Tröskel is never treated as confirmed just because we computed it. The previous rule required the highest failed vote count and the lowest passed count to be exactly adjacent and divisible by five, which succeeds for **zero of 53 Kommuner** — a single anomalous approval poisons it, as with Norrköping's *Beslut fattat* Förslag at 6 votes. It is replaced by an outlier-tolerant estimate: the smallest round value that minimises misclassification across that Kommun's history, reported together with the share of Förslag it agrees with. That recovers a candidate for 49 of 53 Kommuner and returns 200 for Göteborg, which is Göteborgsförslaget's published threshold.

## Consequences

- The agreement share is the operator's confidence signal, not decoration: Bollnäs at 99.5% can be accepted on sight, Motala at 88% says go read the Kommun's own page. A weak score usually means the Kommun changed its Tröskel during the period, so the ops surface should say that rather than implying the estimate is wrong.
- This amends ADR 0006. Staged connect still persists feed URLs and syncs before flipping Ansluten, but connect splits into two requests, because HTTP cannot wait for a human: *stage* syncs with `in_system` false and returns the estimate without saving it, and *confirm* saves the Tröskel as manually verified and flips Ansluten. Today `connectKommun` does the opposite — it flips Ansluten first, then saves an inferred Tröskel nobody approved.
- A staged Kommun's Förslag stay in the database while it is staged and are deleted if the staging expires unconfirmed; the ops surface shows staging age so an abandoned attempt is visible rather than indistinguishable from a deliberate one.

## Considered Options

- **Keep the adjacency rule** — rejected: it has never once succeeded against real data, so the operator's accept/reject step would have nothing to show.
- **Manual entry with the vote distribution as a hint** — rejected, though honest: Tröskel is usually published by the Kommun, but 53 manual lookups is the work we are trying to avoid, and the estimate is good enough to be worth checking rather than sourcing from scratch.
- **Drop Tröskel from the connect flow** — rejected: nothing visitor-facing consumes it *today*, but that is an argument for defining it properly, not for collecting it unconfirmed.
