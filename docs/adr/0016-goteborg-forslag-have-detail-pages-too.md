# Göteborgs förslag have detail pages, and the sync reads them

Göteborg's `/api/matterstatistic` call returns the whole corpus in one authenticated request — every Förslag, active and archived — and it carries `Rubrik`, `Sammanfattning`, `Gäller`, `Status`, `Resultat`, `Röster` and `Slutdatum`. It does not carry the proposal body. The body exists only on the public matter page, under the label **Hela förslaget**.

The sync now fetches that page, per Förslag, on the same terms as every other Kommun's `show/{matter_id}` page: conditional on ADR 0013's skip, landed in the raw payload before anything transforms it, and reading exactly one field off it.

**This supersedes ADR 0013's claim that "Göteborg is unaffected and stays that way."** That bullet was true when it was written and is the thing being changed.

## What this fixes

On 2026-09-20, production held **7,751 Förslag, of which 1,746 had no `description` at all — and all 1,746 were Göteborg**. Not a majority of the description-less rows: all of them. Every other Kommun's corpus was complete. Göteborg is 22.5% of the national corpus, and for search it was 22.5% of the corpus reduced to its title and a one-line summary.

There is no JSON detail endpoint to use instead. `/api/matter/{id}`, `/api/matterdetail/{id}`, `/api/matters/{id}` and six other spellings all return 404; `/api/matterstatistic/{id}` ignores the segment and returns the full corpus. The HTML page is the only source, which is why this is a scrape and not an API call.

## Which page a Förslag is on is decided by its Status

The portal splits its matters across three feeds, and each matter renders on exactly one:

| `Status` | rows | `FeedId` | feed |
|---|---:|---:|---|
| `Samlar underskrifter` | 35 | 1 | Aktuella förslag |
| `Godkänd arkiverad` | 1 685 | 2 | Arkiverade förslag |
| `Inväntar beslut från nämnd` | 17 | 3 | Förslag under behandling |

**Asking the wrong feed is not an error.** `ViewFeedBasic.aspx?FeedId=1&ItemId=13218` for an archived matter returns HTTP 200 with the body "Ogiltigt ärende", and a parser looking for a description finds none. A fetch hardcoded to `FeedId=1` — the obvious reading of the deep-link pattern, which names only feeds 1 and 2 — would have completed without a single error and returned nothing for 98% of the corpus. That is the failure mode this mapping exists to prevent, and it is why `_detail_fields` returning `{}` is treated as "wrong feed, try the next" rather than as an empty page.

A `Status` not in the table costs three requests instead of one: the vocabulary is Göteborg's and they can extend it, and a label we have not seen must never silently cost every Förslag carrying it its body. The module logs a warning naming the unknown label so the table can be corrected.

**A page that renders without the body label is a failure, not an empty body.** The same reasoning one level down, and the first version of this got it wrong: a rendered page missing `Hela förslaget` was read as "this Förslag has no text" and reported as a *successful* fetch — which writes NULL over stored text. But a page that renders every other field and not this one means Göteborg renamed, removed or failed to render it, and a fetch cannot tell that from a genuinely empty body. One upstream rename would therefore blank all 1,746 bodies on the next `--full`. It now falls through to the failure path, which preserves what is stored. The cost is re-fetching a Förslag that really has no body on every run; against the live corpus that is no Förslag at all, since all 52 fetched in the first rollout had one. An empty *value* under the right label is still an answer — that is the Kommun saying so.

## Only the body is read

The matter page also shows **`Röstmål: 200 röster`** — the Kommun's own stated Tröskel — its coordinates, and **`Registrerat av`**, which is the submitter's *full name*.

`_DESCRIPTION_LABEL` is the only label the parser looks for, so the name is never extracted, never normalized and never stored. This is a deliberate narrowness, not an oversight: a scraper that harvests every field it can see acquires personal data as a side effect of wanting text, and then the question of what to do with it is asked after it is already in the database.

`Röstmål` is left on the page for the same reason, though the tension is worth recording. ADR 0010 has Mitt Förslag *estimating* Tröskel from a Kommun's vote history and asking an operator to confirm it, and for Göteborg that estimate stands in for a number the Kommun publishes per Förslag. Reading it would be better data. It would also mean a Tröskel that is per-Förslag rather than per-Kommun, which ADR 0010 explicitly rejects, and that is a product decision rather than a consequence of wanting descriptions. It belongs in its own ADR.

## The skip's premise was false for Göteborg

ADR 0013 skips a detail fetch when, among other conditions, the stored row's `proposal_enrichment.content_hash` is not NULL — "so its details were fetched successfully at least once".

**That inference does not hold.** `content_hash` is computed in `amne.prepare_sync_row` from title, summary and description on *every* sync, for every Kommun, whether or not a detail page was ever read. Göteborg had never had a detail fetch and yet **1,739 of its 1,746 rows already carried a hash**, and only 35 were `voting_active`.

So wiring Göteborg into the detail path and changing nothing else would have satisfied all four skip conditions for roughly 1,704 archived rows on the very first run: no row is new, every hash is present, neither side is `voting_active`, and `title`/`raw_decision`/`end_date` have not moved. The descriptions would never have been fetched, the run would have reported a large `skipped` count as a success, and the corpus would have looked exactly as it did before.

Clearing the Göteborg hashes resolves it directly — a NULL hash forces a fetch — and they have to be regenerated anyway, since `content_hash` is derived from the description and every one of them changes the moment a body lands. That is the mechanism relied on here.

**The premise is still worth naming as a latent defect.** It is not Göteborg-specific: any Förslag that reaches the database already archived, and is enriched before its detail page is ever read, is skippable before its body has been fetched once. Today that window is closed by condition 1 — a brand-new row has no stored state at all — so no live case exists. It reopens for any future path that writes rows ahead of their details. The honest fix is a marker that means what condition 2 claims to mean, rather than a hash that happens to correlate with it.

## `summary` is not a detail column for Göteborg

`prepare_proposal_for_sync` withholds `description`, `summary` and `files` when a detail page could not be read, so the sync never writes text it does not have. That set is correct for the standard provider, where one page supplies all three.

Göteborg's `Sammanfattning` arrives on the statistics API, in the same call as `Rubrik`. It is list data: fresh on every run, and available precisely when the detail page is not. Treating it as detail-owned would discard a value already in hand because of an unrelated failure, and — worse, because it is silent — would pin the *stored* summary over the fresh one on every skip, so a Sammanfattning the Kommun edited would stop landing.

Before this ADR that could not happen: with no detail fetch, every Göteborg row took the "fetched" path. Wiring one in is what put these paths under it. `detail_owned_columns` is therefore a parameter, `("description",)` for Göteborg and the original three for everyone else.

## What this costs

**~0.88s per page**, measured over 12 archived matters on 2026-09-20 (median 0.85s, max 1.12s), of which 0.5s is the module's own rate limit. Göteborg answers faster than Falun's 1.58s measured in ADR 0013.

That puts the archive at **~25 minutes** for 1,685 pages, one time. Steady state is far less: the 35 Aktiva are fetched every run because condition 3 forces it, the 17 under behandling are fetched until they settle, and the archive is skipped unless a Kommun edit moves `title`, `raw_decision` or `end_date`. The daily sync currently runs 1h07m–2h04m against a `timeout-minutes: 360` ceiling, so the recurring addition is small and the one-time backfill fits.

**The rollout is staged, and the control is `detail_statuses`.** The first run takes the 52 non-archived matters; the 1,685-page archive is a later, deliberate run. A Förslag held back is marked `_detail_fetch_skipped` — which is true, we did not ask — so its stored text is written back verbatim and nothing is blanked. The parameter is a rollout control, not a rule, and should be removed once the archive is in.

**The accepted risk is ADR 0013's, unchanged.** A Göteborg archived body edited in place without `title`, `raw_decision` or `end_date` moving will show stale text until `--full`. Göteborg's `Resultat` maps to `raw_decision`, so a decision landing does move a compared field.

## Consequences

- **Göteborg's `sync_runs.skipped` stops being structurally zero.** It read 0 because there was nothing to skip; it will now read a real count, and that count is the audit trail. A run where it collapses to zero means Göteborg started moving a compared field on rows that did not change.
- **`_matter_sets_from_goteborg` is gone.** The active/archived split is now built inside `fetch_goteborg_for_sync` from the same pass that decides each detail fetch, rather than in a second walk over the same items in `jobs/sync_proposals.py`. One reading of `voting_active`, not two.
- **`text_with_structural_line_breaks` is shared** (`etl/extract/html_text.py`) rather than duplicated per extractor. A description whose paragraph breaks depend on which Kommun it came from is a difference the product would carry into search, into `content_hash` and into the summarizer's input forever.
- **`orphan_stamp_allowed` stays unconditionally true for Göteborg.** One feed means no archived fetch that can fail and soften to `[]`, so the ADR 0002 reasoning that makes the flag necessary elsewhere does not apply here. A detail page failing says nothing about whether a matter is listed.
- **The deep-link pattern is now proven for all three feeds**, which is what issue #96 needs to replace Göteborg's shared-portal Röstlänk. It is deliberately not done here: CONTEXT.md defines Röstlänk for Göteborg as the shared portal, and changing it is a product decision with its own ADR, not a side effect of a fetch change.

## Considered Options

- **Ask Göteborg for the description in the statistics API** — not rejected, deferred. It is the right long-term fix and there is an existing relationship and an API key. It cannot be waited on: the platform track already has one open request with Open ePlatform's user association, and the riktningsändring's rule is that search is built on our own normalization rather than on answers that may not come.
- **Scrape only the 52 non-archived matters and leave the archive title-only** — rejected. The archive is where precedent lives, and precedent is the product under the search-first direction. 1,685 bodies for 25 minutes of one-time fetching is not a close call.
- **Derive the FeedId by probing all three feeds for every Förslag** — rejected: three times the requests for a mapping that is deterministic and measurable. Probing is kept as the fallback for an unknown `Status` only.
- **Read `Röstmål` while the page is open** — deferred to its own ADR, as above. The request is already being spent; the objection is to the product change it implies for ADR 0010, not to the cost.
