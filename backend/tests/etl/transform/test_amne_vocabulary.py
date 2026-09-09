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
an agent with a dev branch rather than a gate. `guard_not_production` still
applies: this reads whatever `DATABASE_URL` names, and refuses production.
"""

from __future__ import annotations

import os
import unittest

from etl.infra.db import guard_not_production, load_env
from etl.municipalities import GBG_MUNICIPALITY_SAFE_NAME
from etl.transform.amne import COSINE_EXCLUDED_AMNEN

load_env()

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - psycopg is a hard dependency
    psycopg = None
    dict_row = None

DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("DATABASE_URL_UNPOOLED")


def goteborg_galler_labels() -> set[str]:
    """Every distinct non-empty Gäller label Göteborg has published."""
    guard_not_production(DATABASE_URL)
    with psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT concerns FROM proposals"
                " WHERE municipality_safe_name = %s"
                "   AND concerns IS NOT NULL AND concerns <> ''",
                (GBG_MUNICIPALITY_SAFE_NAME,),
            )
            return {row["concerns"].strip() for row in cur.fetchall()}


@unittest.skipIf(
    psycopg is None or not DATABASE_URL,
    "needs psycopg and a DATABASE_URL naming a Neon dev branch",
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
