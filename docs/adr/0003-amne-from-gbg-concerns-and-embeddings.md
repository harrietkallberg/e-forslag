# Ämne from Göteborg Gäller, else embedding classify

Mitt Förslag owns Ämne as its own field and vocabulary, separate from any Kommun source column. Göteborg's Gäller (`concerns`) is copied into Ämne when present and seeds a small national `ämnen` set (~10 labels); a rare new Göteborg label is promoted into that set. Förslag without a usable source label are assigned by cosine similarity to Ämne prototypes (built from Göteborg exemplars), with weak matches left null. Proposal embeddings are persisted and refreshed only when text is new or changed — never by re-embedding the catalog on each daily sync. Sync copies/promotes labels; a separate job embeds and classifies. **Display** of Ämne on cards, Förslagsdetalj, and Startsida trending (when present; omit when null) is in product scope — **Filter-by-Ämne** remains deferred.

## Decision table

| Situation | Choice |
|---|---|
| Göteborg with `concerns` | `ämne` mirrors current Gäller; backfill existing rows once |
| New Göteborg Gäller string | Promote into `ämnen` + prototype; do not mass-reclassify old rows |
| No source label | Embed text; assign nearest Ämne above threshold, else null |
| Daily sync, text unchanged | Leave embedding and Ämne untouched |
| Text new or title/body changed | Queue embed (all); reclassify only when Ämne did not come from `concerns` |
| Prototype vectors | Mean/multi from Göteborg exemplars per label |
| Product UI display | Show Ämne chip when present; omit when null (cards, detail, trending) |
| Product UI filters | Out of scope until a later decision |

## Considered Options

- **Use `concerns` as the product field** — rejected: Ämne must stay Mitt Förslag-owned and usable for kommuner that never send Gäller.
- **Unsupervised clustering / nearest-neighbor among proposals for labels** — rejected: daily corpus growth would drift chips; taxonomy must be a closed, versioned set.
- **Re-embed or reclassify the full catalog every sync** — rejected: unnecessary with a fixed embedding model; only new/changed text needs work.
- **Classify inline during upsert** — rejected: couples sync success to embedding cost/flakiness; separate job can retry.
- **Force a best-match Ämne always** — rejected: optional Ämne + null on low confidence keeps filters honest later.
- **Auto-expand vocabulary from every Kommun's ad-hoc strings** — rejected: only Göteborg's labels extend the national set.
