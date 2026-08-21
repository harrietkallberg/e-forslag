# Handoff: Ämne classification + generated summaries

## Purpose

This handoff consolidates the agreed refinement of the Ämne pipeline. Existing domain definitions and ADRs remain authoritative where not superseded here.

## Problem Statement

Current Ämne embeddings combine `title + summary + description`. Göteborg proposals normally contribute concise `Rubrik + Sammanfattning`, while other kommuner normally contribute `title + description`, where `description` is the much longer raw proposal body. Göteborg's labeled proposals seed the Ämne prototypes, so the current classifier compares unlike semantic representations.

Non-Göteborg proposals also need concise summaries for frontend display and, later, semantic search / similar-proposal retrieval.

## Current implementation facts

- Ämne processing is a separate background job.
- Current embedding text joins title, summary, and description; change detection hashes that representation.
- Default classification threshold is currently `0.55`.
- Embeddings currently use `openai/text-embedding-3-small` via Vercel AI Gateway.
- Göteborg normalization maps source `Sammanfattning` to internal `summary` and source `Gäller` to internal `concerns`.
- Göteborg proposals with usable `Gäller` seed national Ämne prototypes.
- Non-Göteborg proposals use nearest-prototype cosine similarity above threshold; `Övrigt/annat` is excluded.
- The backend currently has no Anthropic dependency/integration; it already uses environment loading via `python-dotenv`.

## Solution

For non-Göteborg proposals:

1. Summarizer input is `title + description`.
2. Generate `classification_summary` and `public_summary` in one strict structured-output LLM call.
3. Persist both atomically: both accepted or neither.
4. Embed `title + classification_summary` for Ämne.
5. Persist `public_summary` for frontend display and future semantic retrieval.
6. Do not generate a semantic-search embedding yet.

For Göteborg:

- Keep `title + source summary` (`Rubrik + Sammanfattning`) for Ämne exemplars.
- Keep source `Sammanfattning` for public display.
- Do not LLM-summarize Göteborg.
- Reuse existing Göteborg proposal embeddings in this migration because their representation is unchanged.

## LLM provider and configuration

Summary generation must use **Anthropic directly**, not Vercel AI Gateway.

- Authenticate with `ANTHROPIC_API_KEY` from environment/secrets.
- Add/use the official Anthropic Python SDK behind a small summarizer interface.
- Default summary model: **Claude Haiku 4.5**, chosen for low cost, high throughput, structured output, and sufficient Swedish summarization quality.
- Allow environment override, e.g. `ANTHROPIC_SUMMARY_MODEL`.
- A model-only change does not require a `summary_version` bump by default; the version represents the semantic contract.
- Local development: place `ANTHROPIC_API_KEY` in local environment configuration (e.g. the repo's `.env` pattern), never source code or committed files. Verify `.env` is ignored before adding the key.
- CI/deployment/background jobs: provide the key through the environment's secret store; never commit it in workflow YAML, tests, fixtures, docs, or source.
- Vercel AI Gateway remains the separate embedding provider path. Do not route summarization through it.

## Summary contracts

### `classification_summary`

- Swedish.
- Usually ~15–40 words; soft max ~50.
- Focus on concrete requested action/change, subject/object, relevant location, target group, and essential rationale only when it identifies the topic.
- Preserve materially distinguishing details where relevant.
- Exclude evaluative/political framing unless needed to identify the Ämne.
- Never invent missing specifics or pad simple proposals.

### `public_summary`

- Swedish.
- Typically ~25–70 words; 70 is a soft max, not a target.
- Preserve the proposer's POV and substantive framing; do not introduce distancing language such as “förslagsställaren menar”.
- Preserving materially distinguishing concrete details is a hard requirement for future semantic similarity.
- Preserve requested action, important constraints, affected place/object, beneficiaries, quantities/timing/physical characteristics, and central reasoning when present.
- Mostly extractive: prefer the author's wording where practical; lightly paraphrase for compression/coherence.
- Never invent details or fill factual gaps.
- Do not impose a supposedly neutral editorial voice.
- Remove repetition and unnecessary administrative detail.

Do not imitate Göteborg's `Sammanfattning` style exactly; those summaries vary greatly. They are only a rough compactness reference.

## Shared summarizability contract

Both summaries share one atomic decision. Strict output should be equivalent to:

```json
{"can_summarize": true, "classification_summary": "...", "public_summary": "...", "summary_status_reason": null}
```

or:

```json
{"can_summarize": false, "classification_summary": null, "public_summary": null, "summary_status_reason": "no_concrete_proposal"}
```

Generate both when a concrete requested change/action can be identified with reasonable confidence. Bad writing, sparse prose, or strong framing alone is not a rejection reason. Never fill factual gaps.

If a concrete action cannot be identified, generate neither. `can_summarize=false` is a completed content-level outcome, not an infrastructure failure. Use controlled internal reason codes such as `no_concrete_proposal`, `insufficient_content`, `unintelligible_source`; never store chain-of-thought/free-form reasoning.

## Persistence and state

Persist at least:

- `classification_summary`
- `public_summary`
- `summary_version`
- `summary_source_hash`
- `summary_status`
- `summary_attempts`
- `summary_status_reason`

`summary_source_hash` hashes exactly `title + description` for non-Göteborg generation invalidation.

Summarization has its own lifecycle; do not overload `needs_embed`. Suggested states: `pending`, `complete`, `unsummarizable`, `error`.

### Versioning / invalidation

- `summary_version` versions intentional summarization behavior, not provider/model identity.
- Model-only changes do not bump it by default.
- Contract changes that should regenerate old summaries bump it.
- Older versions are stale and proactively backfilled for both Aktivt förslag and Avslutat förslag.
- Title or description changes invalidate both generated summaries through `summary_source_hash`.
- Regeneration is atomic and successful regeneration leads to re-embedding/reclassification.

## Failure behavior

Never fall back to title-only or raw-description embeddings when summarization fails.

### `unsummarizable`

- Successful `can_summarize=false` response.
- Terminal for current source hash + summary version.
- No retry until source/version changes.
- New proposals have no Ämne.
- During migration, clear an old non-Göteborg embedding-derived Ämne once unsummarizable is positively established.

### Infrastructure/model failure

- Examples: timeout, rate limit, invalid structured output, provider failure.
- Maximum 2 automatic attempts total: initial + one retry.
- Second failure → `summary_status = error`; stop automatic retries.
- Keep error details in logs; no persisted `summary_last_error` for now.
- Source/version change or manual requeue can retry later.
- Preserve existing Ämne on `error`.

## Job architecture

Keep AI processing independent of municipality sync success. Use one resumable background job with persisted stages:

```text
source changed / stale version
  → summary pending
  → Anthropic generates atomic summary pair
  → summary complete
  → Vercel AI Gateway embeds title + classification_summary
  → classify against Göteborg Ämne prototypes
  → replace Ämne
```

Successful upstream stages should not be unnecessarily repeated after downstream failures.

## Ämne migration

### Göteborg

- Do not re-embed solely for this migration.
- Existing embeddings remain labeled exemplar vectors.
- Rebuild Ämne prototypes from existing Göteborg exemplar embeddings before evaluating/reclassifying new non-Göteborg representations.

### Non-Göteborg

- Re-summarize, re-embed, and reclassify every proposal, including rows already carrying Ämne.
- Old non-Göteborg embeddings are invalid under the new canonical representation.
- Keep current Ämne visible while migration is pending.
- Replace it only after successful new classification.
- `unsummarizable` clears old Ämne; `error` preserves it.

## Threshold and shadow rollout

Do not automatically reuse `0.55`; representation changes may shift score distributions. Recalibrate from shadow results.

Before mutating production Ämne, shadow-run a representative sample across kommuner/proposal types. Review public-summary faithfulness, concrete-detail preservation, classification-summary consistency, new vs current Ämne, cosine distributions/borderline cases, false classifications, unsummarizable rate/reasons, and systematic Kommun-specific effects.

There is no known non-Göteborg ground truth, so use a manually reviewed qualitative benchmark rather than inventing an accuracy percentage. Ship only when the new classifier is clearly better or at least no worse and a defensible threshold can be selected.

### Shadow review artifact

The shadow system must produce a **nicely formatted Markdown review artifact** for manual inspection. Do not build an admin UI for this.

Use a small, purpose-built evaluation table to persist shadow candidates/results separately from production `amne`. The production `amne` value must remain untouched during shadow evaluation.

The Markdown report should be generated from that evaluation data and should prioritize reviewability over exhaustiveness. Do not dump the entire corpus into one giant table.

At the top, include a compact summary with at least:

- sample size
- municipality coverage
- count / percentage where candidate Ämne equals current Ämne
- count / percentage where candidate Ämne differs
- count / percentage candidate Ämne is null
- `unsummarizable` count / rate by reason
- candidate Ämne distribution
- cosine-score summary and useful borderline bands around the candidate threshold(s)

Then include focused review sections. At minimum:

1. **Representative sample** across several kommuner, Ämnen, source lengths, and proposal styles.
2. **Changed classifications** — every sampled case where candidate Ämne differs from current production Ämne.
3. **Borderline scores** — cases near the threshold being evaluated.
4. **Unsummarizable cases** — enough source context and reason code to judge whether rejection was justified.
5. **Potentially suspicious cases** — e.g. very low/high scores, unusual municipality-specific patterns, or other cases the reporting script can flag deterministically.

For each proposal row, include enough information to make a human judgment without querying Supabase manually. Prefer fields equivalent to:

- Kommun
- proposal identifier or stable reference
- title
- current production Ämne
- candidate Ämne
- cosine score
- `classification_summary`
- `public_summary`
- summary status / unsummarizable reason when relevant

Keep long source bodies out of the main table for readability. For changed, borderline, or unsummarizable cases, include a concise source excerpt or a separate expandable/detail-style Markdown section so the generated summaries can be checked against the source.

The report should make it easy to review **summary quality and classifier quality separately**. A good Ämne assignment does not automatically mean the public summary is faithful, and vice versa.

The reporting step may overwrite/regenerate its Markdown artifact as the shadow run changes; it is an evaluation artifact, not a long-term product record. The evaluation table is only for rollout analysis and can be removed or retired after the migration is accepted unless there is a clear later use.

## Future semantic search

Out of scope now. `public_summary` is deliberately suitable for the future canonical representation:

```text
title + public_summary → semantic-search embedding
```

Do not use raw descriptions as the primary semantic-search vector and do not create/store this second embedding yet.

## Frontend behavior

- Successful non-Göteborg `public_summary` becomes the concise public summary.
- Göteborg continues using source `Sammanfattning`.
- When no generated public summary exists, retain access to the municipality's original text rather than inventing replacement content.
- Never overwrite/delete source `description`.

## User Stories

1. As a visitor, I want concise proposal summaries across kommuner, so long raw submissions are easier to understand.
2. As a visitor, I want public summaries to preserve the proposer's POV, so Mitt Förslag does not editorialize proposals.
3. As a visitor, I want concrete details preserved, so superficially similar proposals remain distinguishable.
4. As a visitor, I want unclear proposals to remain unclear rather than gain invented meaning.
5. As a visitor, I want original source text available when generated summary is unavailable.
6. As a Göteborg visitor, I want source `Sammanfattning` retained.
7. As Mitt Förslag, I want non-Göteborg Ämne classification to compare normalized concise representations with Göteborg exemplars.
8. As Mitt Förslag, I want classification summaries focused on concrete action/topic rather than rhetorical framing.
9. As Mitt Förslag, I want public summaries rich enough for future semantic search.
10. As an operator, I want summary contracts versioned for controlled backfills.
11. As an operator, I want source changes to invalidate summaries deterministically.
12. As an operator, I want unsummarizable content separated from provider failures.
13. As an operator, I want bounded retries.
14. As an operator, I want existing Ämne preserved through provider errors.
15. As an operator, I want unsupported old classifications cleared after a positive unsummarizable outcome.
16. As an operator, I want shadow evaluation before production replacement.
17. As an operator, I want a concise Markdown shadow report, so I can manually judge summaries, disagreements, borderline cases, and threshold quality without an admin UI.
18. As an operator, I want Anthropic summarization isolated from the embedding provider.
19. As a developer, I want Anthropic credentials supplied only through environment/secrets.
20. As a future semantic-search implementer, I want stable `title + public_summary` text ready to embed later.

## Implementation Decisions

- Add generated summaries plus summary lifecycle/version metadata to proposal persistence.
- Keep summarization state distinct from embedding queue state.
- Add dedicated source hash from title + description.
- Generate both summaries atomically with one strict structured-output Anthropic call.
- Add official Anthropic Python SDK behind a summarizer interface.
- Read `ANTHROPIC_API_KEY` only from environment/secrets.
- Default to Claude Haiku 4.5; allow `ANTHROPIC_SUMMARY_MODEL` override.
- Do not use Vercel AI Gateway for summarization; retain it for embeddings.
- Maximum two automatic summary attempts per source/version.
- Keep infrastructure error details in logs.
- Keep municipality sync independent of AI-provider success.
- Extend existing Ämne processing into one resumable staged job.
- Rebuild Göteborg prototypes while reusing Göteborg proposal embeddings.
- Re-summarize/re-embed/reclassify every non-Göteborg proposal.
- Shadow-evaluate and recalibrate threshold before replacing production Ämne.
- Persist shadow candidates in a small evaluation table separate from production Ämne.
- Generate a formatted Markdown review report with summary metrics plus representative, changed, borderline, unsummarizable, and suspicious cases.
- Do not build an admin UI for shadow evaluation.
- Do not build semantic-search embeddings now.

## Testing Decisions

Prefer existing transform/job/store seams. Highest-value seam: staged background-pipeline behavior using deterministic summarizer/embedder doubles and asserting externally visible state/classification outcomes.

Cover at least atomic summary persistence; title/description/version invalidation; model-only changes not forcing version migration; Anthropic provider/model configuration without credential exposure; no Gateway summarization; unsummarizable terminal behavior; two-attempt error behavior; old Ämne preservation on error; clearing on unsummarizable; no fallback representations; Göteborg bypass; prototype reuse; `Övrigt/annat` exclusion; shadow non-mutation; proactive archived backfill; evaluation-table persistence separate from production Ämne; and Markdown report generation that includes disagreement, borderline, unsummarizable, and representative sections.

## Out of Scope

- Semantic-search/similar-proposal implementation and embeddings.
- LLM rewriting Göteborg `Sammanfattning`.
- Changing Göteborg `Gäller`-driven Ämne ownership.
- Expanding Ämne from arbitrary non-Göteborg source categories.
- Replacing/deleting raw descriptions.
- Treating generated summaries as factual verification.
- Persistent per-proposal infrastructure error messages.
- Assuming old cosine threshold remains valid.
- Moving embeddings away from Vercel AI Gateway.
- Building an admin UI for shadow review.

## Suggested skills

- `/codebase-design` — map state machine, Anthropic interface, evaluation table, and Markdown report generation onto existing Ämne boundaries.
- `/tdd` — drive provider boundaries, state transitions, shadow non-mutation, and migration behavior from high-level seams.
- `/implement` — implement only after shadow/migration boundaries are explicit.
- `/code-review` — review for mixed representations, secret leakage, accidental Gateway summarization, production-Ämne mutation during shadow mode, destructive migration, and retry bugs.
- `/diagnosing-bugs` — use for unexpected shadow score/provider/pipeline behavior.

## Confirmation gate

This handoff reflects the completed interview, including the provider decision and shadow-review decision: **Anthropic direct API for summarization using `ANTHROPIC_API_KEY`; Vercel AI Gateway remains for embeddings; shadow results are reviewed through a generated Markdown report backed by a small separate evaluation table.** No further product decisions are intentionally left open.