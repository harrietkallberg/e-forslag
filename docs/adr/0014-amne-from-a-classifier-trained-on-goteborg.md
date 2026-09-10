---
status: proposed
supersedes: ADR-0003, on acceptance
---

# Ämne from a classifier trained on Göteborg's labels

ADR 0003 gives every non-Göteborg Förslag the Ämne whose mean prototype, averaged from Göteborg exemplars, is nearest by cosine similarity. It labels 4,841 of the 5,229 visible non-Göteborg Förslag (93%), but nobody has measured how many of those labels are right, and on inspection it is judged to carry too much bias to refine. It is replaced wholesale, not tuned. A **supervised classifier** is trained on Göteborg's Gäller labels, the only labelled Förslag Mitt Förslag has, and applied to every other Kommun. It reads **structured fields** that an LLM extracts from each Förslag, and it ships only if it beats the cosine on 100 non-Göteborg Förslag hand-labelled blind.

**This ADR stays proposed until the evidence phase reports** (`docs/specs/amne-redesign/`, Phase 0). The decisions below do not depend on that result, except the classifier's input, for which this ADR fixes the decision rule instead of the outcome. If no input beats the cosine on the hand-labelled test, this ADR is revisited, not shipped.

**Paused on 2026-09-11.** A pre-study found Göteborg's labels noisier than this ADR assumed. Proposers pick Göteborg's own majority label for a recurring object only 60–89% of the time, and some objects have no majority at all. So the hand-labelled test is no longer a 100-row spreadsheet. It is the operator's **Ämnesannoteringar**, made blind in FancyCatOps (spec Phase 0):
- where this ADR says "the 100 hand labels", read **the annotated non-Göteborg Förslag**;
- annotated Göteborg Förslag measure how reliable Göteborg's labels are;
- re-checks measure the annotator's own consistency.

Nothing below is built until those annotations are in.

## Decision table

| Situation | Choice |
|---|---|
| Göteborg Förslag with `concerns` | Ämne mirrors Gäller, as under ADR 0003. The classifier never overrides it. |
| Göteborg's Övrigt/Annat | **No Ämne.** Övrigt/Annat is never shown as an Ämne, for any Kommun. |
| Other Kommuner | Multinomial logistic regression over `openai/text-embedding-3-small` embeddings of the chosen input. |
| Classifier predicts Övrigt/Annat | No Ämne. Övrigt/Annat is still trained as a class, so the model learns what fits nowhere instead of pushing it into a real label. |
| Classifier is unsure | No Ämne, when the top probability is below a threshold tuned on Göteborg. |
| What the classifier reads | Structured fields (`objekt` + `platstyp`), unless raw text or a prose summary beats them by **more than 2 percentage points** on the hand-labelled test. *Result: pending Phase 0.* |
| What the LLM produces | One call per Förslag through Vercel AI Gateway returns `atgard` (a closed set), `objekt`, `platstyp`, `plats` and a public summary. |
| Place names | Only in `plats`, which is stored but **never embedded**. |
| Prompt wording | States what to capture, **never how a sentence starts**. |
| Public summary | Stored, **not shown**, until the collections redesign decides where it appears. |
| Ship gate | On the 100 hand labels, a higher share of shown chips is correct than for the cosine, with an Ämne on at least ~70% of them. |
| Rollout | A shadow run over every non-Göteborg Förslag and a reviewed change report, then **one replacement of every non-Göteborg Ämne**. Old and new labels are never mixed. |
| Model versions | Each trained model is a versioned artifact. A new version replaces the old only if it does at least as well on the 100, and then every non-Göteborg Förslag is re-labelled in one run. |
| Retraining | By hand, roughly once a year or when Göteborg adds a label. Never on a schedule. |
| New Göteborg label | Shown on Göteborg's own Förslag at once. It joins the classifier at the next retrain, once it has about 20 examples. |

## Considered Options

- **Tune the cosine prototypes.** Rejected: its accuracy was never measured, and one mean vector per label cannot learn which directions separate the labels. A supervised model learns exactly that from the same Göteborg data.
- **Unsupervised clustering for labels.** Still rejected, as in ADR 0003: a new run redraws everything. The pre-study reproduced the problem: 132 of 246 Förslag that matched no type rule (54%) fell into one incoherent cluster (silhouette 0.128).
- **Classify on raw text.** Tested, not assumed. Raw text keeps redundant topic words (hund, koppel, rastgård), and a one-line summary has one chance to name the thing. But Göteborg Förslag have no description, only a title and an official summary averaging 135 characters, while other Kommuner average 733 characters of description. The model would train on one shape of text and run on another. Phase 0 measures which effect dominates.
- **A prose summary in prescribed syntax.** Rejected: with "begin with an infinitive verb", 76 summaries opened "anlägga en" and 57 "sätta upp". That inflates similarity with the prompt's own grammar. Fields avoid it, and a prose variant is tested only without prescribed syntax.
- **Let the LLM pick the Ämne.** Rejected: there's no dependable confidence to abstain on, and labels shift whenever the model or prompt changes.
- **Nearest neighbours over Göteborg.** Rejected: label noise passes straight through.
- **Let the classifier override Göteborg's labels.** Rejected: those Förslag are the training data, so the prediction is circular, and it would visibly contradict the Kommun.
- **Retrain automatically.** Rejected for the reason ADR 0003 gave for closed sets: chips would change without anyone reviewing them.
- **An embedder comparison.** Deferred. Every Gateway candidate costs well under a dollar per full corpus, but changing the embedder and the classifier together would make any change in the score impossible to attribute.

## Consequences

- **Carried over from ADR 0003:** Mitt Förslag owns Ämne and its vocabulary; Ämne is optional; only Göteborg's labels extend the vocabulary; a separate job does the work, not the sync; display is in scope and Filter-by-Ämne is not.
- **Reversed from ADR 0003:** a new Göteborg label no longer leaves old rows untouched. A shipped model version re-labels every non-Göteborg Förslag, so that one model is responsible for all of them.
- **Göteborg's 155 Övrigt/Annat Förslag lose their chip.**
- **Göteborg's labels are noisy, so the hand-labelled test is the number to trust.** The proposer appears to pick the label. "Fler papperskorgar i grönområden" is labelled Gata, park och lekplatser, but "… i stadsdelen Majorna" is labelled Övrigt/Annat. 29 titles occur more than once (77 Förslag), 9 of them with conflicting labels. Cross-validation on Göteborg keeps each duplicate group on one side of the split, and it measures agreement with noisy labels, not correctness.
- **The 100 hand labels both choose the input and gate the ship,** so the reported number is slightly optimistic. That is accepted with three candidate inputs.
- **`toPublicProposal` must stop preferring `public_summary` before any are generated.** It does today (`backend/api/lib/toPublicProposal.js:39-42`). Left alone, generating public summaries would rewrite visitor text on every card before the collections redesign has decided anything.
- **`amnen.prototype`, and the cosine code that fills it, are removed** after the switch-over.
- **`atgard` and `plats` are not used for Ämne.** They exist because collections will need them: "Stoppa vindkraftverket" and "Bygg vindkraft" share an object and ask for opposite things.
