# Handoff: /to-tickets for Testförslag, generated summaries, and Göteborg Ämne evaluation

## Next agent's assignment

Use the repository's `/to-tickets` workflow to turn the settled decisions in this handoff into small, implementation-ready GitHub issues.

Work from the existing Wayfinder map [#75](https://github.com/harrietkallberg/mittmedborgarforslag/issues/75) and its related decision tickets. Do not run `/to-spec`: the user wants tracer-bullet implementation tickets, not a single new specification issue.

Follow `/to-tickets` exactly:

1. Read the relevant repository instructions, domain glossary, ADR, existing handoff, Wayfinder issues, and current implementation.
2. Draft complete vertical slices, each independently verifiable and sized for a fresh agent context.
3. Identify only genuine blocking dependencies.
4. Present the proposed ticket breakdown and dependency edges to the user for approval.
5. After the user approves, create one GitHub issue per ticket, in dependency order, with the `ready-for-agent` label.
6. Reference Wayfinder map #75 as the parent context.
7. Use GitHub's native blocking relationships where available; otherwise include explicit blocker issue references.
8. Do not close, edit, or otherwise modify the existing parent or Wayfinder issues unless the user separately requests that.
9. Avoid specific file paths and implementation snippets in published ticket bodies; repository paths below are orientation for this handoff only.


## Read first

- `AGENTS.md`
- `.agents/skills/to-tickets/SKILL.md`
- `docs/agents/issue-tracker.md`
- `docs/agents/triage-labels.md`
- `docs/agents/domain.md`
- `CONTEXT.md`
- `docs/adr/0003-amne-from-gbg-concerns-and-embeddings.md`
- `docs/handoffs/2026-08-22-amne-summary-classification-handoff.md`
- [#75 — Spec the next Ämne pipeline after shadow review](https://github.com/harrietkallberg/mittmedborgarforslag/issues/75)
- [#77 — Dump shadow Ämne disagreements and nulls with full source text](https://github.com/harrietkallberg/mittmedborgarforslag/issues/77)
- [#78 — Decide when a Förslag may be unsummarizable](https://github.com/harrietkallberg/mittmedborgarforslag/issues/78)
- [#79 — Choose Ämne assignment: embeddings, LLM-from-list, or hybrid](https://github.com/harrietkallberg/mittmedborgarforslag/issues/79)
- [#80 — Specify what text is embedded for classification](https://github.com/harrietkallberg/mittmedborgarforslag/issues/80)
- [#81 — Write the ship/hold rule for this shadow pipeline](https://github.com/harrietkallberg/mittmedborgarforslag/issues/81)

The existing source-dump review found 47 `unsummarizable` records, including many clearly legitimate Förslag. It also exposed ambiguous Ämne boundaries and classified-null cases. Those findings motivate the decisions below.

## Settled product decisions

### 1. Testförslag are detected deterministically before AI work

Add a persisted boolean field to the Supabase `proposals` table:

`is_test_proposal`

Detect tests during proposal ingestion/sync, before the proposal can be queued for summarization, embedding, or classification.

Normalize capitalization, surrounding whitespace, and optional terminal punctuation. Mark a proposal as a test when its **entire title or its entire description** matches an explicitly recognized test word or complete test phrase.

Initial recognized expressions:

- `test`
- `testar`
- `testa`
- `testförslag`
- `test med namn`
- `testar med namn`
- `detta är ett test`

Examples:

| Title | Description | Expected |
| --- | --- | --- |
| Simhall | TEST | Test |
| Test | Förslag om en ny lekplats | Test |
| Test | Test | Test |
| test med namn | testar med namn | Test |
| Testa att köpa in blommor till biblioteket | Fler besökare skulle komma dit | Not a test |
| Blommor till biblioteket | Vi borde testa att köpa in blommor | Not a test |

Do not mark a genuine proposal as a test merely because a normal sentence contains `test`, `testar`, or `testa`.

For confirmed Testförslag:

- Persist `is_test_proposal = true`.
- Set `summary_status = skipped_test`.
- Do not call the summarization provider.
- Do not generate or retain generated summaries for the test.
- Do not generate or retain a classification embedding for the test.
- Do not classify it or use it as an Ämne exemplar.
- Exclude it from shadow evaluation and evaluation denominators.
- Exclude it from the public proposals API and all visitor-visible surfaces, similarly to `Ej längre listad`.
- Keep the source proposal persisted internally; this is filtering, not deletion.
- Recompute test status when the source title or description changes so a formerly test-like proposal can become eligible again.

### 2. Empty/unusable source is distinct from Testförslag

Handle deterministically empty or genuinely unusable source separately:

- `summary_status = invalid_source`
- `summary_status_reason = empty_source` or `unintelligible_source`, as appropriate.

Never fabricate a proposal intention. Do not spend an LLM call on clearly empty input.

Keep this distinct from:

- `skipped_test`: deliberately recognized Testförslag.
- `error`: provider, infrastructure, timeout, invalid-response, or other technical failures.
- `complete`: valid generated summaries.

Do not use vague wording, short length, implicit intent, poor spelling, or an attachment reference alone as reasons to treat otherwise understandable source as invalid.

### 3. Every genuine non-Göteborg Förslag receives both summaries

A genuine non-test, usable non-Göteborg Förslag must receive generated summaries regardless of whether its requested action is explicit, implicit, short, poorly written, or phrased as a wish, complaint, or question.

The summarizer's task is to preserve the intention in fewer words without inventing missing details.

Examples:

- `Belysning ekebystigen` + `Gatan är svart och många promenerar där.` → `Förbättra belysningen längs Ekebystigen.`
- `Cykelgångtunnel` + `Se bifogad fil.` → `Förslag om en gång- och cykeltunnel.`
- `Fritidsbank` + `Kommuninvånare borde kunna låna utrustning gratis.` → `Starta en fritidsbank där invånare kan låna utrustning gratis.`

The current `can_summarize = false` / `no_concrete_proposal` / `unsummarizable` path must no longer reject genuine proposals.

Keep both existing generated summaries:

- `classification_summary`: concise action, intention, object, relevant location, and target group; suitable for Ämne classification.
- `public_summary`: visitor-facing, readable, faithful to the proposer's perspective, and able to retain useful details and motivation.

Generate both atomically in one structured LLM call. The additional cost is primarily extra output tokens; source and system-prompt input are not duplicated.

Preserve bounded retries for actual provider/infrastructure failures.

### 4. Retain the embedding-based Ämne classifier

Keep the current embedding classifier. Do not switch to an LLM-from-list classifier or a hybrid classifier.

The intended classification representation is:

`title + classification_summary`

Classify against the closed national Ämne vocabulary derived from Göteborg's existing categories.

Do not expand the national vocabulary using arbitrary category strings from other kommuner.

Preserve the existing provider separation: Anthropic for generated summaries; the configured embedding-provider path for embeddings.

### 5. Göteborg production behavior stays unchanged

For production Göteborg Förslag:

- Keep Göteborg's own source summary for visitors.
- Keep Göteborg's own `Gäller`-derived Ämne.
- Do not replace Göteborg's summaries with generated summaries.
- Do not replace Göteborg's existing product Ämne with model predictions.

Generated Göteborg summaries and new Göteborg evaluation embeddings are permitted **only** in the isolated shadow-evaluation workflow described next.

Apply the Testförslag rules consistently where relevant, including excluding Göteborg test records from public results, exemplar construction, and evaluation.

### 6. Evaluate the classifier against a held-out Göteborg dataset

The evaluation question is:

> Does an embedding of `title + classification_summary` predict the same Ämne that Göteborg already assigned to the Förslag?

Start from Göteborg proposals with a valid existing municipal Ämne.

Exclude and report counts for:

- Testförslag.
- Invalid-source proposals.
- Proposals missing a usable existing Göteborg category.
- Categories deliberately unavailable to the classifier, including `Övrigt/annat`, unless the existing exclusion policy is deliberately changed.

Within shadow evaluation only:

1. Generate classification summaries for eligible Göteborg Förslag.
2. Embed `title + classification_summary`.
3. Use a fixed-seed, category-stratified split into training, tuning, and untouched evaluation subsets.
4. Build **shadow** Ämne prototypes from the training subset.
5. Tune thresholds or other allowed classifier settings on the tuning subset only.
6. Predict Ämne for the untouched evaluation subset.
7. Compare each predicted Ämne against Göteborg's existing assigned category.

Do not train or build category prototypes from the proposals used in the final evaluation subset.

Do not mutate:

- Production Göteborg source summaries.
- Production generated-summary fields.
- Production Göteborg embeddings.
- Production Ämne assignments.
- Production Ämne prototypes.

Shadow summaries, embeddings, prototypes, classifications, and metrics must remain isolated. Pay special attention to the existing implementation: shadow evaluation must not accidentally rebuild real production prototype rows.

A paired comparison using `title + Göteborg's existing source summary` may also be useful, but the primary reference is Göteborg's existing Ämne and the primary candidate representation is `title + generated classification_summary`.

### 7. Report honest metrics and apply the agreed release gate

Report at least:

- Exact agreement: exact predicted-category matches divided by all eligible held-out evaluation proposals.
- Coverage: proposals receiving a predicted category divided by all eligible held-out evaluation proposals.
- Adjudicated agreement: exact matches plus manually reviewed, independently accepted alternative categories divided by all eligible held-out evaluation proposals.
- Category-level results.
- Excluded counts.
- Null/unclassified counts.
- Threshold used.
- Split sizes and reproducibility seed.
- Confusion/disagreement examples that make alternative-category judgments reviewable.

A proposal that receives no predicted Ämne remains in the agreement denominator and counts as a failure.

Because some Förslag legitimately fit more than one Ämne, a consistent human-review rubric may accept an alternative category as correct for adjudicated agreement. Do not automatically count every disagreement as acceptable.

Required release benchmark:

`adjudicated agreement >= 95%`

Always report exact agreement and coverage separately. Never call adjudicated agreement “95% exact accuracy” when the exact match rate is lower.

No separate minimum coverage threshold has been chosen; disclose coverage and count null predictions as agreement failures.

### 8. Release boundaries

Test filtering and improved genuine-proposal summarization may ship independently once their behavioral tests pass.

Do not ship production classification changes until the isolated Göteborg evaluation passes the agreed acceptance gate.

Göteborg production summaries and Göteborg production Ämne remain unchanged.

### 9. Migration, backfill, and existing records

The resulting implementation tickets must collectively address:

- Add `is_test_proposal` using a new migration; do not rewrite a previously applied migration.
- Backfill existing Testförslag and ensure they are no longer publicly visible.
- Mark test rows as `skipped_test` without an LLM call.
- Reevaluate the flag when title or description changes.
- Reprocess legitimate proposals previously rejected as `unsummarizable`.
- Increment the summary semantic-contract version.
- Preserve valid existing production Ämne while a replacement is pending.
- Do not clear a legitimate proposal's existing Ämne merely because of a summarization provider failure.
- Prevent stale generated summaries, embeddings, and classifications from surviving source changes or a newly detected test flag.
- Keep municipal sync independent from successful AI-provider execution.

## Existing implementation facts to verify

- The existing summary contract explicitly allows structured refusals and `unsummarizable` outcomes.
- Non-Göteborg summary generation already produces `classification_summary` and `public_summary` in one call.
- The existing default cosine threshold is 0.55; do not assume this remains correct for the new representation.
- Göteborg currently bypasses generated summaries and mirrors `concerns` / `Gäller` into product Ämne.
- The prior handoff describes concise Göteborg exemplar input, but the current Göteborg embedding helper also includes the full description.
- The isolated shadow evaluation should use the same concise candidate representation on its training, tuning, and evaluation sides rather than silently mixing old source representations.
- Existing shadow behavior must be reviewed for accidental production prototype mutation.
- `Övrigt/annat` is intentionally excluded from embedding assignment under the current architecture.
- Existing APIs already suppress certain visitor-invisible Förslag; Testförslag should follow the same product outcome.

## Proposed implementation ticket breakdown

Use this only as a starting point. The next agent must confirm granularity and genuine blocking edges with the user before publishing.

1. **Flag Testförslag and hide them from visitors.** Deliver persistent test detection, skipped AI processing, and public-API exclusion as one verifiable vertical slice. Blocked by: none.
2. **Handle empty and unusable Förslag without model calls.** Deliver distinct invalid-source handling, no fabricated summaries, and no unnecessary provider calls. Blocked by: none unless concrete code exploration proves a true dependency on ticket 1.
3. **Generate both summaries for every genuine non-Göteborg Förslag.** Deliver the revised structured-summary contract, no content-level rejection for meaningful proposals, and retained technical retry behavior. Blocked by: tickets 1 and 2.
4. **Reprocess previously rejected genuine Förslag safely.** Deliver versioned backfill, source-change invalidation, safe existing-Ämne preservation, and recovery of previously rejected rows. Blocked by: ticket 3.
5. **Classify genuine Förslag from title plus classification summary.** Deliver the retained embedding classifier with the agreed concise representation and closed Ämne vocabulary. Blocked by: ticket 3.
6. **Run isolated Göteborg shadow evaluation.** Deliver generated evaluation-only summaries, stratified train/tune/evaluation datasets, isolated prototypes, and no production-data mutation. Blocked by: ticket 5.
7. **Report Göteborg agreement and enforce the classification release gate.** Deliver exact/adjudicated agreement, coverage, exclusions, category results, and the 95% adjudicated release gate. Blocked by: ticket 6.

Avoid adding unnecessary sequential dependencies: the backfill ticket should not automatically block shadow evaluation unless the actual implementation requires it.

## Preferred behavioral testing seams

Prefer existing public or high-level seams and deterministic in-memory adapters:

1. Proposal ingestion/sync: test-phrase normalization, persisted flags, queue decisions, and recovery after source changes.
2. Background Ämne pipeline: generated summary pairs, no provider calls for tests/invalid source, preserved retry behavior, embeddings, and classifications.
3. Public proposals API: Testförslag never appear to visitors.
4. Shadow evaluation: stratified isolated splits, shadow-only prototype construction, threshold tuning, accurate metrics, and no production mutations.

Test observable behavior rather than private helpers or implementation details.

## Wayfinder decisions now resolved

- [#78](https://github.com/harrietkallberg/mittmedborgarforslag/issues/78): genuine proposals always get summaries; deterministic tests and invalid source are explicit pre-LLM outcomes.
- [#79](https://github.com/harrietkallberg/mittmedborgarforslag/issues/79): retain the embedding-based classifier.
- [#80](https://github.com/harrietkallberg/mittmedborgarforslag/issues/80): embed `title + classification_summary`.
- [#81](https://github.com/harrietkallberg/mittmedborgarforslag/issues/81): require an isolated Göteborg holdout and at least 95% adjudicated agreement; report exact agreement and coverage.
- [#77](https://github.com/harrietkallberg/mittmedborgarforslag/issues/77): existing diagnostic evidence; already completed.
- [#75](https://github.com/harrietkallberg/mittmedborgarforslag/issues/75): parent context; do not edit or close it as part of ticket publishing.

## Existing implementation references

These references are for the next agent's orientation only. Do not copy them into the published ticket descriptions:

- `backend/src/etl/infra/summarizer.py`
- `backend/src/etl/transform/amne.py`
- `backend/src/etl/load/proposals_store.py`
- `backend/src/etl/load/shadow_evaluations_store.py`
- `backend/src/etl/transform/amne_shadow_report.py`
- `backend/src/jobs/embed_classify_proposals.py`
- `backend/migrations/010_amne_summaries.sql`
- `backend/api/lib/toPublicProposal.js`
- Existing public proposals API routes and visitor-visibility filters.
- `backend/tests/etl/infra/test_summarizer.py`
- `backend/tests/etl/transform/test_amne.py`
- `backend/tests/etl/transform/test_amne_pipeline.py`

## Suggested skills

- `/to-tickets` — required next step; draft the ticket breakdown, get approval, then publish GitHub issues labeled `ready-for-agent`.
- `/codebase-design` — use if necessary to choose clean vertical slices and high-value existing seams.
- `/domain-modeling` — use only if the user asks to formalize new domain terms or explicitly revise an ADR.
- `/tdd` — for the subsequent implementation agent, using agreed behavioral seams.
- `/implement` — after approved implementation tickets exist.
- `/code-review` — after implementation, checking both repository standards and ticket requirements.
