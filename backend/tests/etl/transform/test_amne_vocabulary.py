"""Pin the cosine exclusion to the Gäller vocabulary the corpus actually holds.

`COSINE_EXCLUDED_AMNEN` is a string match against data written by Göteborg, so
it is only correct to the extent that the string is the one Göteborg publishes.
It was not: the constant held `"Övrigt/annat"` and the corpus holds
`"Övrigt/Annat"`, so the exclusion never fired and 300 non-Göteborg Förslag
across 44 Kommuner were cosine-assigned the junk drawer ADR 0003 forbids. The
unit test that should have caught it built its prototypes from the same typo.

`tests/etl/transform/test_amne.py` pins the spelling in CI. This file is the
other half: it reads the Gäller labels out of a real corpus and fails if the
excluded label is not among them, so the constant cannot drift away from the
data again without something saying so.

It skips wherever there is no corpus to read — CI has no Neon credentials, and
a schema-only branch has no Förslag — which makes it a tripwire for a human or
an agent with a dev branch rather than a gate.

It is the one test that reads a populated database rather than the throwaway
schema `neon_test_schema` builds, because an empty schema has no vocabulary to
check against; that is the whole point of it. It still goes through
`etl.infra.db`, so the production tripwire that refuses the production branch
applies here too.
"""

from __future__ import annotations

import os
import unittest

from etl.infra.db import DIRECT_ENV, POOLED_ENV, connect, fetch, load_env
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME
from etl.transform.amne import COSINE_EXCLUDED_AMNEN

load_env()


def goteborg_galler_labels() -> set[str]:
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
@unittest.skipIf(
    not (os.environ.get(POOLED_ENV) or os.environ.get(DIRECT_ENV)),
    f"needs {POOLED_ENV} or {DIRECT_ENV} naming a Neon dev branch"
    " carrying the corpus",
)
class CosineExclusionMatchesTheRealVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.labels = goteborg_galler_labels()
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


if __name__ == "__main__":
    unittest.main()
