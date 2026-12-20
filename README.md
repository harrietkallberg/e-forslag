# Vad händer med e-förslagen?

Swedish kommuner let residents submit e-förslag (citizen proposals) that others can vote on. Every night this repo collects them from 53 kommuner and asks what happens to them. It publishes the answers as a statistics page and as a public dataset.

The repo holds code and our readings only. The fetched förslag are not in the repo or its history: they are kept in a private Hugging Face dataset, and a cleaned copy is published (see [ADR-0014](docs/adr/0014-data-lives-on-hugging-face.md)).

## Where to find it

- **Report (statistics page):** <https://harrietkallberg.github.io/e-forslag/>, in Swedish.
  - [Alla etiketter](https://harrietkallberg.github.io/e-forslag/labels.html): every label a kommun uses and how we read it.
  - [Så gjorde vi](https://harrietkallberg.github.io/e-forslag/metod.html): the method.
- **Public dataset:** <https://huggingface.co/datasets/harrietkallberg/e-forslag>, replaced every night.
  - Contents: the förslag with links removed, and personal details masked. The title and body are left out for förslag the kommun no longer lists.
  - It also has our readings under `readings/`, licensed CC BY 4.0. The förslag texts belong to the people who wrote them.
  - Its card describes every file and has a *How to use* section with Python that loads it into one table. The card's source is [`fetch/dataset-card.md`](fetch/dataset-card.md).
- **Contact and takedowns:** mittmedborgarforslag@gmail.com. Write if you wrote a förslag and want it removed, or if you see personal details we missed.

## Main findings

Based on 7,910 archived förslag as of 2026-12-18. The page shows current figures.

- **Most förslag are about streets, traffic and leisure.** Those three areas make up 73 % of them. The most common topics are cycle paths, lighting and playgrounds.
- **Most förslag stop at the vote.** 73 % of those not still being processed never got a decision, almost all because they got too few votes.
- **The labels rarely say how it went.** Kommuner use 103 different labels, and about half of them are unclear. For 69 % of the förslag that reached the vote threshold, the label doesn't say what was decided. Only 71 are surely approved.
- **Easy förslag do worse in the vote.** One förslag in five is cheap, quick and fully within the kommun's power. These reach the vote threshold less often than others: 25 %, against 31 % overall.
- **Votes bunch just over the threshold.** Where the threshold is set decides most of how many förslag pass it. Among kommuner with at least 30 förslag, the share goes from 4 % to 75 %.

The full figures and caveats are in [`docs/research/0141-statistics-notebook.md`](docs/research/0141-statistics-notebook.md). How feasible a förslag is, and what area it concerns, was graded by Claude Opus 5.5. A hand check of 100 grades accepted 99–100 % of them ([`docs/research/0142-feasibility.md`](docs/research/0142-feasibility.md)).

## How it works

- **The nightly fetch** ([`.github/workflows/nightly.yml`](.github/workflows/nightly.yml)) runs these steps:
  1. Downloads the private dataset into `data/`.
  2. Fetches every kommun (`fetch/`) and uploads what changed.
  3. Builds the statistics.
  4. Exports the public dataset.
  5. Deploys `site/` to GitHub Pages.
- **The site** (`site/`) is plain HTML and JavaScript with no build step.
- **Our readings** (`docs/research/`) are changed through PRs. They cover how each label is read, plus the feasibility grades and the hand check of them.

To work on the fetch locally:

```sh
pip install pytest -r fetch/requirements.txt
python fetch/hf_datasets.py download   # needs HF_TOKEN with access to the private dataset
cd fetch && python -m pytest
```

## Docs

- [`CONTEXT.md`](CONTEXT.md): the glossary. Code uses English names and the page uses Swedish values ([PCR-0002](docs/pcr/0002-english-code-swedish-values.md)).
- [`docs/adr/`](docs/adr/): the decisions behind the design.
- [`docs/research/`](docs/research/): the statistics notebook and the feasibility grading.
