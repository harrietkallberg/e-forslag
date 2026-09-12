"""Keep the tracked Gäller vocabulary honest against the corpus it describes.

`COSINE_EXCLUDED_AMNEN` is a string match against data written by Göteborg, so
it is only correct to the extent that the string is the one Göteborg publishes.
It was not: the constant held `"Övrigt/annat"` and the corpus holds
`"Övrigt/Annat"`, so the exclusion never fired and 300 non-Göteborg Förslag
across 44 Kommuner were cosine-assigned the junk drawer ADR 0003 forbids. The
unit test that should have caught it built its prototypes from the same typo.

`tests/fixtures/goteborg_galler_vocabulary.json` is Göteborg's label set as
committed to the repo, and `tests/etl/transform/test_amne.py` checks production
against it in CI. This file is the other half: it reads the Gäller labels out of
a real corpus and fails when the fixture and the corpus disagree — a label
Göteborg has added (ADR 0003 expects the vocabulary to grow when it does), or
one it has stopped publishing. That failure is the prompt to update the fixture,
and updating it makes somebody say, in a tracked diff, whether the new label is
another residual — the decision nothing was asking anyone to make before.

It skips wherever there is no corpus to read — CI has no Neon credentials, and
a schema-only branch has no Förslag — which makes it a tripwire for a human or
an agent with a dev branch rather than a gate. That is why the fixture exists at
all: it is what CI can check when this cannot run.

It is the one test that reads a populated database rather than the throwaway
schema `neon_test_schema` builds, because an empty schema has no vocabulary to
check against; that is the whole point of it. It still goes through
`etl.infra.db`, so the production tripwire that refuses the production branch
applies here too. Like every database test here it is opt-in (RUN_NEON_TESTS=1)
and refuses unless NEON_BRANCH names a dev branch (`tests/neon_test_schema.py`).
"""

from __future__ import annotations

import os
import unittest

from goteborg_galler_vocabulary import VOCABULARY_PATH
from goteborg_galler_vocabulary import goteborg_galler_labels as tracked_labels
from neon_test_schema import needs_neon

from etl.infra.db import DIRECT_ENV, POOLED_ENV, connect, fetch, load_env
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME
from etl.transform.amne import COSINE_EXCLUDED_AMNEN

load_env()


def published_galler_labels() -> set[str]:
    """Every distinct non-empty Gäller label Göteborg has published."""
    with connect() as conn:
        rows = fetch(
            conn,
            "SELECT DISTINCT concerns FROM proposals"
            " WHERE municipality_safe_name = %s"
            "   AND concerns IS NOT NULL AND concerns <> ''",
            (GBG_MUNICIPALITY_SAFE_NAME,),
        )
    return {row["concerns"].strip() for row in rows}


# The same pair `etl.infra.db.database_url` accepts, so the test runs wherever
# the ETL itself would connect rather than skipping on a branch that only names
# the unpooled string.
@needs_neon(
    bool(os.environ.get(POOLED_ENV) or os.environ.get(DIRECT_ENV)),
    f"needs {POOLED_ENV} or {DIRECT_ENV} naming a Neon dev branch"
    " carrying the corpus",
)
class CosineExclusionMatchesTheRealVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.labels = published_galler_labels()
        if not cls.labels:
            raise unittest.SkipTest(
                "this branch carries no Göteborg Gäller labels to check against"
            )

    def test_every_excluded_label_is_one_goteborg_actually_publishes(self):
        self.assertTrue(COSINE_EXCLUDED_AMNEN)
        unknown = sorted(set(COSINE_EXCLUDED_AMNEN) - self.labels)
        self.assertEqual(
            unknown,
            [],
            "COSINE_EXCLUDED_AMNEN names labels absent from Göteborg's Gäller "
            f"vocabulary, so the exclusion cannot fire for them. Known: "
            f"{sorted(self.labels)}",
        )

    def test_the_tracked_vocabulary_still_matches_what_goteborg_publishes(self):
        """The live tripwire for ADR 0003's "may grow when Göteborg introduces
        a new label" — the case CI cannot see.

        A new label is not a bug by itself. It is a decision nobody has made
        yet: whether it is another residual, which cosine must never assign.
        Failing here is what puts that decision in front of someone.
        """
        added = sorted(self.labels - tracked_labels())
        removed = sorted(tracked_labels() - self.labels)

        self.assertEqual(
            (added, removed),
            ([], []),
            f"{VOCABULARY_PATH} no longer matches Göteborg's Gäller vocabulary."
            f" Added: {added}. Gone: {removed}. Update the fixture, and if an"
            " added label is another junk drawer, put it in residual_labels and"
            " in etl.transform.amne.COSINE_EXCLUDED_AMNEN too (ADR 0003).",
        )


if __name__ == "__main__":
    unittest.main()
