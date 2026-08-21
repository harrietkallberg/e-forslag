# Handoff: Ämne classification + generated summaries

## Purpose

This handoff consolidates the decisions from the product/architecture interview for refining the Ämne pipeline. The next session should turn this into an implementation plan and then implement it only after confirming the spec still matches the intended behavior.

The current Ämne architecture and vocabulary are already documented in `docs/adr/0003-amne-from-gbg-concerns-and-embeddings.md` and `CONTEXT.md`. This handoff intentionally builds on those rather than replacing their domain definitions.

## Problem Statement

Mitt Förslag currently embeds a canonical text made from `title + summary + description` and uses those vectors for Ämne classification.

That creates a representation mismatch:

- Göteborg proposals typically contribute `Rubrik + Sammanfattning` and have no raw `description` in the normalized row.
- Other kommuner typically contribute `title + description` and no `summary`.
- The non-Göteborg `description` is the raw proposal body and can be much longer, noisier, and stylistically different from Göteborg's `Sammanfattning`.

Göteborg's labeled proposals seed the Ämne prototypes, so classifying long raw proposal bodies against prototypes built from concise Göteborg summaries risks comparing unlike semantic representations.

There is a second product need: non-Göteborg proposals should eventually have a concise public-facing summary suitable for users and later semantic search / similar-proposal retrieval.

## Current implementation facts

These are repository facts, not new decisions:

- The separate job is `backend/src/jobs/embed_classify_proposals.py`.
- The main Ämne logic is in `backend/src/etl/transform/amne.py`.
- `proposal_embed_text()` currently joins title, summary, and description.
- `proposal_content_hash()` currently hashes the same combined representation.
- The default classifier threshold is `0.55`.
- The default embed batch size is `100`.
- The current embedding model default is `openai/text-embedding-3-small` via Vercel AI Gateway.
- Göteborg's API fetch keeps source fields largely intact. During normalization, source `Sammanfattning` becomes internal `summary`, and source `Gäller` becomes internal `concerns`.
- Göteborg proposals with a usable `Gäller` mirror that value into Mitt Förslag's `Ämne` and serve as labeled exemplars for prototypes.
- Non-Göteborg proposals are assigned the nearest Ämne prototype by cosine similarity when above the threshold.
- `Övrigt/annat` is excluded from cosine assignment.
- Existing proposal vectors are persisted and only refreshed when the current pipeline decides content changed.

## Solution

Introduce an LLM summarization stage for non-Göteborg proposals before embedding/classification.

For non-Göteborg proposals:

1. Use `title + description` as the source given to the summarizer.
2. Generate two summaries in one strict structured-output call:
   - `classification_summary`
   - `public_summary`
3. Persist both summaries atomically. Either both are accepted or neither is.
4. Use `title + classification_summary` as the canonical Ämne embedding representation.
5. Keep `public_summary` for frontend display and future semantic search / similar-proposal retrieval.
6. Do not generate the future semantic-search embedding yet.

For Göteborg proposals:

- Keep using `title + source summary` (`Rubrik + Sammanfattning`) for the existing Ämne exemplar representation.
- Keep using source `Sammanfattning` for public display.
- Do not run Göteborg through the LLM summarizer.
- Keep existing Göteborg proposal embeddings during this migration because their canonical representation is unchanged.

## Summary contracts

### `classification_summary`

Purpose: provide a compact, consistent semantic representation for broad Ämne classification.

Contract:

- Swedish.
- Usually about 15–40 words; soft maximum around 50 words.
- Focus on the concrete requested action/change, subject/object, relevant location, target group, and essential rationale only when it materially identifies the topic.
- Preserve materially distinguishing concrete details when they matter to the topic.
- Exclude evaluative/political framing unless it is needed to identify what the proposal is about.
- Do not invent missing specifics.
- Do not pad simple proposals just to reach a target length.

### `public_summary`

Purpose: concise public-facing representation now and canonical semantic-search representation later.

Contract:

- Swedish.
- Typically about 25–70 words; 70 is a soft maximum, not a target.
- Preserve the proposer's point of view and substantive framing rather than adding distancing language such as “förslagsställaren menar”.
- Preserve materially distinguishing concrete details. This is a hard requirement because those details will matter for future semantic similarity.
- Preserve the central requested action, important constraints, affected place/object, intended beneficiaries, quantities/timing/physical characteristics when present, and central reasoning where useful.
- Be mostly extractive: prefer the author's own wording and phrasing where practical; paraphrase lightly when needed for coherence/compression.
- Do not invent details or fill factual gaps.
- Do not force a supposedly neutral editorial voice.
- Avoid repetition and unnecessary administrative detail.

The generated summaries should not try to mimic Göteborg's `Sammanfattning` style exactly. Göteborg summaries vary substantially in tone and information density. They are useful as a rough reference for compactness, not as a style template.

## Shared summarizability contract

`classification_summary` and `public_summary` share one summarizability decision.

The LLM should use strict structured output equivalent to:

```json
{
  "can_summarize": true,
  "classification_summary": "...",
  "public_summary": "...",
  "summary_status_reason": null
}
```

or:

```json
{
  "can_summarize": false,
  "classification_summary": null,
  "public_summary": null,
  "summary_status_reason": "no_concrete_proposal"
}
```

Generate the pair when a concrete requested change/action can be identified with reasonable confidence. Bad writing, sparse prose, or strong political framing is not by itself a reason to reject generation.

If the source does not support a concrete requested action, generate neither summary. `can_summarize=false` is a completed content-level outcome, not an infrastructure failure.

Use a small controlled set of internal reason codes for unsummarizable proposals, such as:

- `no_concrete_proposal`
- `insufficient_content`
- `unintelligible_source`

Do not store chain-of-thought or free-form model reasoning.

## State and persistence decisions

Add proposal-level persistence for at least:

- `classification_summary`
- `public_summary`
- `summary_version`
- `summary_source_hash`
- `summary_status`
- `summary_attempts`
- `summary_status_reason`

`summary_source_hash` is a dedicated hash of the non-Göteborg source representation used for generation: `title + description`.

Do not overload the existing `needs_embed` flag to represent summarization state. Summarization has its own lifecycle.

Suggested summary states:

- `pending`
- `complete`
- `unsummarizable`
- `error`

The exact storage encoding can follow existing project conventions.

### Versioning

`summary_version` represents the intentional summarization contract, not merely the underlying model/provider version.

- Changing the LLM model alone does not require bumping `summary_version` by default.
- Bump `summary_version` when the desired summarization behavior/contract changes and existing summaries should be regenerated.
- Proposals with an older `summary_version` are stale and eligible for regeneration.
- Version migrations should proactively backfill both Aktivt förslag and Avslutat förslag. Generated summaries are small text artifacts and should not use the lazy-storage strategy being considered for historical bilagor.

### Invalidation

For non-Göteborg proposals:

- The summarizer receives `title + description`.
- A change to either title or description changes `summary_source_hash` and invalidates both summaries.
- Regeneration is atomic: one call produces both summaries, and both are persisted together.
- Successful regeneration invalidates the old classification representation and should lead to re-embedding/reclassification.

## Failure behavior

Do not fall back to title-only or raw-description embeddings when summarization fails. Mixed representations would undermine the classifier consistency this change is intended to create.

Distinguish content-level unsummarizability from infrastructure/model failure:

### `unsummarizable`

- Successful model response with `can_summarize=false`.
- Persist as a completed outcome for the current `summary_source_hash + summary_version`.
- Do not retry automatically until source content changes or `summary_version` changes.
- New proposals remain without Ämne.
- During migration, once a proposal is positively determined to be unsummarizable, clear any old non-Göteborg embedding-derived Ämne because the new canonical pipeline cannot support a trustworthy classification.

### Infrastructure/model failure

Examples: timeout, rate limit, malformed structured response, provider failure.

- Maximum 2 automatic attempts total per source/version: initial attempt + one retry.
- After the second failed attempt, persist `summary_status = error` and stop automatic retries.
- Keep infrastructure error details in logs rather than adding `summary_last_error` to the proposal row for now.
- A source change, summary-version change, or manual requeue can make an error proposal eligible again.
- If an existing proposal enters `error` during migration, keep its existing Ämne. An infrastructure failure is not evidence that the old classification is wrong.

## Job architecture

Keep summarization/embedding/classification separate from municipality sync success, consistent with ADR 0003.

Use one resumable background job with persisted stages rather than multiple independently scheduled jobs.

Conceptual flow for non-Göteborg:

```text
source changes / stale summary version
        ↓
summary pending
        ↓
LLM → classification_summary + public_summary
        ↓
summary complete
        ↓
embed title + classification_summary
        ↓
classify against Göteborg Ämne prototypes
        ↓
replace Ämne and finish
```

A stage failure must leave enough persisted state for a later run to continue safely without redoing successful upstream work unnecessarily.

## Ämne migration

This is an intentional classifier-representation migration.

### Göteborg

- Do not re-embed Göteborg simply for this migration.
- Existing Göteborg embeddings remain the labeled exemplar vectors because their canonical representation remains `title + Sammanfattning`.
- Rebuild Ämne prototypes from the existing Göteborg exemplar embeddings before evaluating/reclassifying the new non-Göteborg representation.

### Non-Göteborg

- Every non-Göteborg proposal should be re-summarized, re-embedded, and reclassified under the new representation, including rows that already have an Ämne.
- The old non-Göteborg embeddings should not be treated as valid once the new pipeline takes over.
- While a proposal is waiting for migration, keep its current Ämne visible.
- Replace the old Ämne only after the new summarization → embedding → classification path succeeds.
- Exception: a successful `unsummarizable` result clears the old Ämne, because that is a deliberate content-level conclusion.
- `error` preserves the old Ämne.

## Classifier threshold

Do not automatically carry the current `0.55` cosine threshold into the new classifier representation.

Treat `0.55` only as a reference point. The score distribution may shift materially when non-Göteborg vectors change from `title + raw description` to `title + classification_summary`.

Recalibrate the threshold from the shadow evaluation before production values are replaced.

## Shadow rollout

Do not immediately replace production Ämne values.

First run the new pipeline in shadow mode on a representative sample across multiple kommuner and proposal types. Preserve production `amne` while inspecting the new outputs.

Review at least:

- faithfulness of `public_summary`
- preservation of important concrete details
- consistency of `classification_summary`
- new Ämne versus current Ämne
- cosine score distributions
- borderline classifications
- obvious false classifications
- `unsummarizable` rate and reasons
- systematic differences by Kommun caused by writing style/length

There is no known non-Göteborg ground-truth dataset, so do not invent an arbitrary numerical accuracy target. Use a manually reviewed benchmark and qualitative acceptance criteria.

Only proceed with the production backfill/reclassification when the reviewed sample shows the new pipeline is clearly better or at least no worse than the current classifier and the threshold can be defended from observed score behavior.

## Future semantic search

Do not build semantic search in this change.

However, design `public_summary` as the future canonical semantic-search representation.

Future representation:

```text
title + public_summary → semantic-search embedding
```

Do not use the raw description as the primary semantic-search vector. Raw bodies vary too much in length and structure between kommuner.

Do not generate/store this second semantic-search embedding now. Persisting a versioned, high-quality `public_summary` is sufficient preparation.

## Frontend behavior

For non-Göteborg proposals, `public_summary` is intended to become the concise user-facing summary when successfully generated.

Göteborg continues to use source `Sammanfattning`.

If a non-Göteborg proposal is `unsummarizable` or has no generated public summary, the UI must still retain access to the municipality's original source text; the exact presentation fallback can be finalized during implementation without inventing a replacement summary.

Generated summaries must never overwrite or destroy the source `description`.

## User Stories

1. As a visitor, I want concise summaries of proposals from different kommuner, so that I can quickly understand what is being proposed without reading long raw submissions.
2. As a visitor, I want generated summaries to preserve the proposer's actual point of view, so that Mitt Förslag does not editorialize or sanitize the proposal.
3. As a visitor, I want important concrete details to survive summarization, so that I can distinguish superficially similar proposals.
4. As a visitor, I want unclear proposals to remain unclear rather than be confidently rewritten with invented meaning.
5. As a visitor, I want the original proposal text to remain available even when a generated summary is unavailable.
6. As a visitor browsing Göteborg proposals, I want Göteborg's existing `Sammanfattning` to remain the public summary rather than receiving an unnecessary AI rewrite.
7. As Mitt Förslag, I want non-Göteborg Ämne classification to compare concise normalized representations against Göteborg exemplars, so that long raw descriptions do not dominate cosine similarity.
8. As Mitt Förslag, I want `classification_summary` to focus on the concrete requested action rather than political rhetoric, so that Ämne reflects what the proposal is about.
9. As Mitt Förslag, I want `public_summary` to retain rich distinguishing details, so that it can later support semantic search and similar-proposal retrieval.
10. As an operator, I want generated summaries to be versioned, so that an intentional summarization-contract change can trigger a controlled backfill.
11. As an operator, I want source changes to invalidate generated summaries deterministically, so that stale summaries are not silently retained.
12. As an operator, I want unsummarizable proposals separated from provider failures, so that content problems are not retried forever and infrastructure failures are not mistaken for content judgments.
13. As an operator, I want bounded retries, so that failed model calls do not create a permanent expensive retry tail.
14. As an operator, I want old Ämne values preserved during migration errors, so that temporary provider failures do not degrade the public product.
15. As an operator, I want old Ämne values cleared when a proposal is positively unsummarizable under the new contract, so that known-unsupported classifications are not retained indefinitely.
16. As an operator, I want the new classifier evaluated in shadow mode, so that production classifications are not replaced before the new representation and threshold have been reviewed.
17. As a future semantic-search user, I want semantically important details captured in `public_summary`, so that similar-proposal search can distinguish genuinely related ideas.
18. As a future semantic-search implementer, I want a stable `title + public_summary` representation ready to embed later, so that search can be added without first re-normalizing the entire corpus.

## Implementation Decisions

- Extend the proposal persistence model with two generated summaries plus summary lifecycle/version metadata.
- Keep summarization state distinct from the existing embedding queue state.
- Add a dedicated source hash for summary invalidation based on title + description.
- Use one strict structured-output LLM call to generate both summaries atomically.
- Use at most two automatic attempts per source/version.
- Keep error details in logs; persist only the state needed to control retries and explain unsummarizable content.
- Keep municipality sync independent of AI-provider success.
- Extend the existing separate Ämne background processing into a resumable staged pipeline rather than adding multiple independent cron jobs.
- Rebuild Göteborg prototypes but reuse Göteborg proposal embeddings for this migration.
- Re-summarize/re-embed/reclassify every non-Göteborg proposal under the new representation.
- Shadow-evaluate before replacing production Ämne values.
- Recalibrate cosine threshold from shadow results.
- Do not build/store semantic-search embeddings yet.

## Testing Decisions

Prefer the existing transform/job/store seams rather than introducing many new test layers.

The highest-value seam is the staged background pipeline behavior: given proposal source/state plus deterministic summarizer/embedder doubles, assert externally visible persistence transitions and classification outcomes.

Existing prior art already lives around:

- Ämne transform/classification tests
- embedder tests
- proposal store tests
- sync/write-mode tests

Tests should cover externally meaningful behavior rather than private helper implementation details.

At minimum cover:

- non-Göteborg complete summary pair persists atomically
- source title change invalidates both summaries
- source description change invalidates both summaries
- summary-version bump invalidates stale summaries
- model-only configuration change does not itself require summary-version migration
- `can_summarize=false` persists terminal `unsummarizable` with a controlled reason code
- `unsummarizable` clears an old non-Göteborg Ämne
- first infrastructure failure remains retryable
- second infrastructure failure enters `error`
- `error` preserves an existing Ämne
- successful new classification replaces an old Ämne only after upstream stages succeed
- no raw-description or title-only fallback embedding occurs on summary failure
- Göteborg bypasses LLM summarization
- Göteborg source `Sammanfattning` remains the public representation
- Göteborg embeddings remain reusable for prototype rebuild
- classifier excludes `Övrigt/annat` as today
- threshold is configurable and shadow evaluation can inspect scores/assignments without mutating production Ämne
- archived proposals are eligible for proactive summary-version backfill

## Out of Scope

- Implementing semantic search or similar-proposal retrieval.
- Generating/storing a semantic-search embedding from `public_summary` now.
- Rewriting Göteborg's `Sammanfattning` with an LLM.
- Changing Göteborg's `Gäller`-driven Ämne ownership behavior.
- Expanding the national Ämne vocabulary from arbitrary non-Göteborg source categories.
- Replacing or deleting source proposal descriptions.
- Using generated public summaries as proof that the proposal's factual claims are true.
- Adding persistent per-proposal infrastructure error messages to the database in this first version.
- Assuming the existing cosine threshold remains valid.

## Further Notes

The most important semantic distinction is that the two generated summaries serve different purposes:

- `classification_summary` is intentionally stripped of evaluative framing so the broad Ämne is based on the requested action/topic.
- `public_summary` intentionally preserves the proposer's POV and concrete distinguishing details because it is public-facing and intended for future semantic retrieval.

This is not a contradiction: the public artifact should preserve voice, while the classification artifact should reduce irrelevant framing noise.

The new pipeline intentionally avoids representation fallback. If summarization cannot complete, do not embed the raw body or title-only as a substitute.

## Suggested skills for the next agent

- `/codebase-design` — map the staged state machine cleanly onto the existing Ämne job/store boundaries before editing.
- `/tdd` — drive the state transitions and migration behavior from existing high-level seams.
- `/implement` — implement only after the shadow-mode and migration boundaries are explicit.
- `/code-review` — review especially for mixed old/new embedding representations, accidental destructive migration behavior, and retry-state bugs.
- `/diagnosing-bugs` — use if shadow output reveals unexpected score shifts or prototype/classification anomalies.

## Confirmation gate

This handoff reflects the shared understanding reached in the interview. Before implementation, the next agent should verify that this document still matches the intended product behavior and should not silently add new product decisions.