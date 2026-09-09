"""Göteborg's Gäller vocabulary, tracked in the repo so CI has something to check.

`etl.transform.amne.COSINE_EXCLUDED_AMNEN` is a string match against data
Göteborg writes, so it is correct only while it matches what Göteborg publishes.
It did not: the constant read `"Övrigt/annat"` against a corpus that says
`"Övrigt/Annat"`, the exclusion never fired, and 300 non-Göteborg Förslag across
44 Kommuner were cosine-assigned the junk drawer ADR 0003 forbids. The unit test
that should have caught it built its prototypes from the same typo.

Two different failures live here and they need different tripwires.

**A casing or padding drift** — the original bug — cannot recur: `amne.py`
compares `label.strip().casefold()`, so a near-miss spelling is inert rather
than silent. That is structural and needs no fixture.

**Göteborg introducing a new label** can, and ADR 0003 says outright that the
national vocabulary "may grow when Göteborg introduces a new label". If the new
one is another residual — a second junk drawer — nothing in the code would know
to exclude it, and nothing in CI could tell, because CI has no corpus to read.
So the corpus's vocabulary is committed as data instead:

- `fixtures/goteborg_galler_vocabulary.json` holds every distinct Gäller label
  Göteborg publishes, and which of them are residual.
- `tests/etl/transform/test_amne.py` runs in CI and asserts the production
  constant against the fixture — the exclusion set *is* the fixture's residual
  set, and every residual label is one the vocabulary actually contains.
- `tests/etl/transform/test_amne_vocabulary.py` needs a populated dev branch and
  asserts the fixture against the live corpus, so a label Göteborg adds shows up
  as a red test naming it. Updating the fixture is then a tracked diff in which
  somebody has to say whether the new label is residual — which is the decision
  that was silently never made before.

Neither half works alone: the fixture without the live check drifts, and the
live check without the fixture cannot run where CI does.
"""

from __future__ import annotations

import json
from pathlib import Path

VOCABULARY_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "goteborg_galler_vocabulary.json"
)


def _document() -> dict:
    return json.loads(VOCABULARY_PATH.read_text(encoding="utf-8"))


def goteborg_galler_labels() -> set[str]:
    """Every Gäller label the tracked vocabulary says Göteborg publishes."""
    return set(_document()["labels"])


def residual_labels() -> set[str]:
    """The junk-drawer labels cosine must never assign (ADR 0003)."""
    return set(_document()["residual_labels"])
