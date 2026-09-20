# Ämne classification is stood down; embedding becomes one pass

The embed/classify/summarize job is deleted. In its place there is `jobs.embed_proposals`: one pass that turns the queued Förslag's title + summary + description into a vector and stores it. Nothing assigns Ämne, nothing generates a summary, no prototypes are rebuilt, and no shadow evaluation runs.

This retires the pipeline ADR 0003 built and supersedes the classification half of it. ADR 0014 — the Göteborg-trained classifier meant to replace the cosine prototype — stays paused and is now paused with nothing running underneath it.

## Why now

The riktningsändring makes search the product. Retrieval is what has been measured (char-n-gram at 0.61 recall@10 against BM25's 0.36), and none of the measured work depends on a national Ämne being assigned to every Förslag. Classification was infrastructure for a browse-first product that no longer exists.

Keeping it running would also be keeping something *wrong* running. Three things were found while removing it:

**The cosine prototype was still live and still assigning.** ADR 0014 was written to replace it and then paused, so the prototype it replaced went on setting Ämne on every run. The riktningsändring asks explicitly whether it is still active and whether it should be frozen or removed. It was, and it is removed.

**The summary stage was a gate that never opened.** `prepare_sync_row` withheld `needs_embed` from non-Göteborg Förslag until a generated `classification_summary` completed. It never completed for anybody: all **6,005** non-Göteborg rows sat at `summary_status = 'pending'`, `needs_embed = false`, and **zero** rows in the entire corpus had a `public_summary` or a `classification_summary`. The summarizer had produced nothing, ever, while gating the embedding of everything outside Göteborg. That is issue #94 seen from the data rather than from the backlog.

**455 rows hold an Ämne that CONTEXT.md forbids.** It says plainly that Övrigt/Annat is never an Ämne. 300 non-Göteborg rows across 44 Kommuner carry it anyway — the exact bug `amne.py` documented, where the exclusion constant read `"Övrigt/annat"` against a corpus spelling it `"Övrigt/Annat"`, so it never fired. The code was fixed; **the data it produced was never cleaned up**. The other 155 are Göteborg rows where the label was *mirrored* from `Gäller`, which the exclusion never covered because it only ever guarded cosine assignment.

## What replaces it

**One embed pass, run by hand.** `embed-proposals.yml` is `workflow_dispatch:` only, and here that is the decision rather than a pause. The pass must run *after* the text is complete: an embedding taken from a Förslag whose description has not landed is a vector of its title, and nothing recomputes it until the text moves again. That is the sequencing rule around ADR 0016's Göteborg backfill, and a cron would break it silently.

**One `needs_embed` rule for every Kommun:** the text changed, or there is no embedding yet. The summary gate is gone with the summarizer.

**One embed text for every Kommun.** `proposal_embed_text` used to fork, embedding the *generated* summary for non-Göteborg Förslag on the assumption their description was the long, messy side. With nothing generating summaries there is nothing to fork on, and a single form is what keeps a Göteborg vector and a Falun vector comparable in the same space — which is the only reason to keep embeddings at all now.

**The residual rule moved to where labels enter Ämne.** `amne_from_concerns` returns None for Övrigt/Annat, so Göteborg's mirroring stops writing it. Previously the rule guarded only cosine assignment, which is no longer the path that exists.

## What is kept, and what is merely left alone

- **Göteborg still mirrors its own `Gäller` into Ämne.** That is not classification: it is the Kommun's word for what its Förslag is about, and CONTEXT.md allows a Kommun-supplied topic label into Ämne. Label promotion into `amnen` is unchanged.
- **Existing Ämne values are frozen, not cleared.** 7,268 rows have one. They are shown to visitors on proposal cards, so deleting them is a visible product change and was not part of this decision. They are now a historical artifact of a retired classifier, and **should not be trusted as evidence of anything** — 455 of them are known to be wrong by CONTEXT.md's own rule. Clearing those 455 is a small, separate data fix.
- **The schema is untouched.** `classification_summary`, `public_summary`, `summary_status`, `summary_attempts`, `summary_version`, `summary_source_hash` and the `amne_shadow_evaluations` table all remain, unwritten. Dropping columns on production is its own migration and its own decision; vestigial columns cost a little confusion and no correctness, and the tests that used to assert a lifecycle over them now assert only that the sync leaves them alone.
- **Embeddings themselves are kept.** They are cheap (`openai/text-embedding-3-small`, ~2.3M tokens for the whole corpus) and the retrieval direction is not yet settled — the measured winner is char-n-gram, `pg_trgm` is untested, and a dense arm may still earn its place. What is being retired is *classification*, not vectors.

## Consequences

- **Nothing assigns an Ämne to a non-Göteborg Förslag any more.** New Förslag outside Göteborg will simply have none. If Ämne is to remain a visitor-facing filter or chip, that is now a gap with no process behind it, and ADR 0014 is the place it gets closed.
- **`ANTHROPIC_API_KEY` is no longer read by any job.** The summarizer was its only consumer. The repository secret can be removed once nothing else claims it.
- **~2,600 lines are gone** — the job, the summarizer adapter, the shadow report and its store, the cosine and prototype machinery, and the six test modules that covered them. Git holds it; this ADR is the pointer for anyone restarting classification.
- **The code that reads the retired columns still exists on the API side.** `toPublicProposal` folds `public_summary` over the source summary. With nothing writing it, that fold is inert rather than wrong, and removing it belongs with the schema cleanup.

## Considered Options

- **Leave the job in place but never run it** — rejected. It was already dispatch-only and still shaped the sync: the summary gate held `needs_embed` false for 6,005 rows precisely because the job was expected to run one day. Dormant code that changes live behavior is worse than deleted code that git remembers.
- **Keep summarization, drop only classification** — rejected. It has produced nothing in its entire existence, it gates embedding, and a generated summary sits close to the riktningsändring's rule that the model may organize and point but never conclude. If summaries return, they should return with a purpose and an ADR.
- **Clear the 7,268 existing Ämne values along with the classifier** — rejected here as out of scope. It is visitor-visible, and "leaving the task of classifying for now" is a pause, not a purge. The 455 CONTEXT.md violations are worth clearing on their own merits.
