---
license: other
license_name: mixed
# Off: the viewer keeps converted copies on a branch of its own, which could
# still serve a body the nightly export has since left out.
viewer: false
language:
  - sv
pretty_name: E-förslag from Swedish Kommuner
size_categories:
  - 1K<n<10K
---

# E-förslag from Swedish Kommuner

Citizen proposals (Förslag) published on the e-förslag systems of Swedish Kommuner, fetched every night by the GitHub repository [harrietkallberg/e-forslag](https://github.com/harrietkallberg/e-forslag), together with the project's own readings of them.

This dataset is replaced nightly, and no earlier versions are kept. It is a copy: voting, submitting and the Förslag themselves stay on each Kommun's own system.

## Files

- `forslag/<kommun-id>.json`: one file per Kommun, a list of its Förslag: id, title, body, recipient, end date, votes, Etikett (the Kommun's own text, verbatim) and whether voting is open. A Förslag the Kommun no longer lists carries `ej_langre_listad` with the date it was last seen. A Förslag whose body could not be fetched the last time it was tried carries `details_pending: true`, and its body may be out of date until a later night succeeds.
- `kommuner.json`: the Kommuner fetched, with their Tröskel (the votes a Förslag needs) and the date each was last fetched.
- `kommun-kontakt.json`: each Kommun's public contact address.
- `galler.json`: the fixed list of areas (Gäller) a Förslag can concern.
- `readings/`: our readings of the Förslag:
  - `grades.csv`: Genomförbarhet (kostnad, tid, Rådighet), Gäller, Nyckelord and a short description for each Förslag
  - `review.csv`: a sample of 100 grades checked by hand
  - `agreement.csv`: how often the hand check agreed, per axis
  - `label-states.csv`: how we read each Kommun's Etikett
  - `keyword-merges.csv`: Nyckelord merged into one another

## How to use

The dataset viewer is off, so download the files and read them yourself. In Python, with `pip install huggingface_hub pandas`, this builds one table with a row per Förslag, joined with its Kommun and our readings of it:

```python
import json
from pathlib import Path

import pandas as pd
from huggingface_hub import snapshot_download

root = Path(snapshot_download("harrietkallberg/e-forslag", repo_type="dataset"))

# One row per Förslag, with the Kommun it belongs to.
forslag = pd.concat(
    [
        pd.DataFrame(json.loads(path.read_text(encoding="utf-8"))).assign(kommun_id=path.stem)
        for path in sorted((root / "forslag").glob("*.json"))
    ],
    ignore_index=True,
)

# The Kommun's name and Tröskel.
kommuner = pd.json_normalize(json.loads((root / "kommuner.json").read_text(encoding="utf-8")))
forslag = forslag.merge(
    kommuner[["id", "name", "troskel.votes"]].rename(columns={"id": "kommun_id", "troskel.votes": "troskel"}),
    on="kommun_id",
)

# Our readings: Genomförbarhet, Gäller and Nyckelord.
grades = pd.read_csv(root / "readings" / "grades.csv", dtype={"proposal_id": str})
forslag = forslag.merge(
    grades.drop(columns="key").rename(columns={"municipality_id": "kommun_id", "proposal_id": "id"}),
    on=["kommun_id", "id"],
    how="left",
)
```

A Förslag is identified by its Kommun and its id together: ids repeat across Kommuner. In `grades.csv` these are `municipality_id` and `proposal_id`. The files are plain JSON and CSV, so any other tool works too; the download is also on the dataset's *Files and versions* tab.

Since the dataset is replaced every night, note the date you downloaded it when you cite figures from it.

## What differs from the Kommuner's own pages

- No links: a Förslag's page and attachments at the Kommun, the Kommuner's feed addresses and URLs inside the texts are removed.
- Email addresses, phone numbers and personnummer in the texts are replaced with a marker such as `[e-post borttagen]`. The masking is automatic and may miss some.
- Names of private persons, such as the author or a neighbour, are replaced with `[namn borttaget]`. A name after a sign-off ("Mvh Anna") is masked by rule every night; other names were found by Claude in a pass we run from time to time, so a new or changed Förslag may still show a name until the next one. In a hand check of 50 Förslag at random, no name was missed. Officials and politicians named in their role, street and place names and companies are kept. Our own descriptions and rationales are written without the names of private persons.
- The title and body of a Förslag the Kommun no longer lists are left out (`null`), and so are our summaries and grading rationales for it.

## Licence

- **Our readings** (everything under `readings/`, and `galler.json`) are ours, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **The Förslag texts** belong to the people who wrote them. They are not ours to license; we publish them as the Kommuner did.

## How the readings were made

Genomförbarhet, Gäller and Nyckelord are graded by Claude Opus 5.5, not by the Kommuner or by people. The method and the hand-checked sample are described at [Så gjorde vi](https://harrietkallberg.github.io/e-forslag/metod.html); the sample review is `readings/review.csv`. The Etikett readings are ours too, and the Etikett itself is always kept as the Kommun wrote it.

## Taking a Förslag down

If you wrote a Förslag and want it out of this dataset, or see personal details we missed, email mittmedborgarforslag@gmail.com with the Kommun and the Förslag's title. We remove it from the next night's export and keep it out of every later one.
