# Ämne redesign: spec set

Source of truth: **ADR 0014**, which replaces ADR 0003. The ADR is the contract; do not re-litigate it. If an ADR, this spec and the code contradict each other, stop and raise it instead of deciding on your own.

Phases 1–4 follow Phase 0 and do not start until it reports. Each phase lists what it may not decide.

## Rules that bind every phase

1. **Stay in your worktree, on your branch.** One agent, one worktree, one branch.
2. **Database access is the `development` Neon branch family only.** Never connect to `production` (`br-muddy-band-b1apd9ov`). Migrations are applied to production by the human.
3. **Never inline credentials** (database URLs, the Gateway key, anything else) in code, commits, PR bodies, notebooks or reports.
4. **Do not touch `frontend/`.** The visitor surfaces are being redesigned separately.
5. **Visitor text does not change.** In particular, generated public summaries do not reach visitors (Phase 1).
6. **All LLM and embedding calls go through Vercel AI Gateway.**
7. **Out of scope:** collections, the finer ~50-type vocabulary, Filter-by-Ämne, and an embedder comparison.

## Phase 0 — Ämnesannotering *(the Ämne work is paused until this reports)*

Göteborg's labels proved too noisy to be the answer key (see the Phase 0 spec). The operator annotates blind in FancyCatOps instead.

- **Build the page:** `phase-0-annotation-page.md`.
- **Annotate over several days.** Every visible Förslag in a fixed random order, about 1 in 20 of them re-checks.
- **Analyse afterwards, outside the page:**
  - the operator's own consistency, from the re-checks;
  - Göteborg's reliability, from annotated Göteborg Förslag against their Gäller label;
  - the answer key, from annotated non-Göteborg Förslag.
- **Exit:** the input comparison from ADR 0014 is re-run against the annotations with real embeddings, one extraction model and the cosine baseline. The result is written into the ADR, and the ADR is accepted or revisited.

The researcher's pre-study (TF-IDF, LLM answer key) is superseded as evidence. Its 100-row spreadsheet and the rule sheet are shelved.

## Phase 1 — Summarizer on the Gateway

- **Output of `etl/infra/summarizer.py`,** from one Gateway call per Förslag with structured output:
  - `atgard`: one of införa/utöka, bevara/skydda, stoppa/förbjuda/ta bort, ändra/förbättra, annat;
  - `objekt`: a generic noun phrase, no proper names;
  - `platstyp`: a kind of place, or null;
  - `plats`: the proper names;
  - `public_summary`;
  - the existing `can_summarize` / status-reason path, unchanged.
- **The prompt says what to capture, never how a sentence begins.** Keep it in Swedish.
- **Schema:** `backend/migrations/neon/0004_…` adds the field columns to `proposal_enrichment`. `classification_summary` is kept only if Phase 0 chose the prose input.
- **Re-summarizing:** raise `CURRENT_SUMMARY_VERSION` (`etl/transform/amne.py:17`) so every row is regenerated.
- **Keep visitor text as it is:** `toPublicProposal` stops overriding `summary` with `public_summary`. Its docstring and the `proposal_enrichment` column comment change with it.
- **Choosing the default model:** compare Haiku 4.5, Gemini 3.8 Flash and Qwen3.8-27B on the same 100 Göteborg Förslag (10 per label).
  - The classifier score is a sanity check. The human reads 50 of the 100 side by side, mostly ones that name a place, and checks place-stripping, `objekt` and `atgard`.
  - A model that fails the reading test is out. If the scores are within a few points, the reading picks.
- **May not decide:** the classifier's input, the threshold, anything about Ämne.

## Phase 2 — Training and the ship gate

- **A training script,** outside the nightly job, with scikit-learn as a dev-only dependency. It trains a multinomial logistic regression on Göteborg Förslag.
  - Five-fold cross-validation, repeated three times. Förslag with the same normalized title (lowercase, alphanumerics only) stay in one fold.
  - Regularization and the "too unsure" threshold are chosen within the training folds.
  - Övrigt/Annat is a class.
- **The artifact** is a versioned JSON file holding the model version, the labels, weights and biases, the threshold, the input variant, the embedder id and a hash of the training set. The nightly job loads it and predicts in plain Python, with no numpy.
- **The gate:** the model is scored on the annotated non-Göteborg Förslag against the cosine baseline. It passes if it has a higher share of correct shown chips, with coverage of at least ~70%. The report goes to the human, who decides.
- **May not decide:** lowering the bar, or reusing the annotations for further tuning after the gate.

## Phase 3 — The job and the shadow run

- **`jobs/embed_classify_proposals.py`** embeds the chosen input and classifies with abstention. Göteborg keeps its mirrored Gäller label, and Övrigt/Annat maps to no Ämne everywhere (`amne_from_concerns` included).
- **Connection fix:** line 55 opens a raw `connect(database_url())`. Give it the reconnecting connection the sync got in #109.
- **Shadow mode** reuses `amne_shadow_evaluations`.
  - A migration renames `cosine_score` to a neutral name and adds the model version.
  - The 1,124 rows from the 2026-08-22 cosine trial are cleared.
- **The report** covers every non-Göteborg Förslag: chips that change, appear or disappear, broken down by Kommun and by label. It flags any Kommun where one label, or no Ämne, dominates.
- **Exit:** the human reviews the report and approves the switch-over.

## Phase 4 — Switch-over

- **One run replaces every non-Göteborg Ämne.** Göteborg's Övrigt/Annat rows lose their Ämne.
- **Remove the cosine path:** prototype building, `COSINE_EXCLUDED_AMNEN`, and `amnen.prototype`, the last with a migration.
- **Re-enable** the job's schedule (`.github/workflows/embed-classify-proposals.yml:6-7`).
- **Update ADR 0014** with the measured numbers.

## Upkeep (runbook, written in Phase 4)

- **Retrain by hand,** roughly once a year or when Göteborg adds a label.
- **A new version must do at least as well on the annotations,** then re-labels every non-Göteborg Förslag in one run.
- **A new Göteborg label** joins the classifier once it has about 20 examples. Until then it appears only on Göteborg's own Förslag.

## Open until Phase 0 reports

- The classifier's input: structured fields, raw text or prose.
- Whether `classification_summary` survives.
- The exact wording of the `atgard` values.
