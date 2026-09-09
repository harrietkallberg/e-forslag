"""The ETL's Status resolution against the real `proposals_public`.

ADR 0009 makes `proposals_public` the authority on Status, but the ETL cannot
read it: the view omits exactly the rows reconcile most needs to see. So
`resolve_standardized_decision` re-states the view's CASE in Python, and its
docstring promises the two move together. Nothing else enforces that promise —
the other tests restate the view's branches in Python too, so both sides could
drift and stay green. ADR 0011 is precisely the kind of rule someone edits in
the view alone.

This test is the enforcement. It seeds one corpus, reads Status out of the real
view *and* out of `NeonProposalsStore`, and compares them row by row. Every
disagreement it tolerates is named and asserted, so an unintended one fails.

Skipped without DATABASE_URL_UNPOOLED, which is the case in CI.
"""

import unittest

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

from etl.load.proposals_store import NeonProposalsStore
from etl.transform.decision_mapping import apply_standardized_decision

MUNICIPALITY = "falun-2080"
DELISTED_AT = "2026-01-01T00:00:00+00:00"

# ADR 0005's closed national set.
NATIONAL_STATUS = (
    "Avvisat utan publicering",
    "Utreds ej, för få röster",
    "Ej längre listad",
    "Genomförs ej",
    "Utredning pågår",
    "Beslut fattat",
    "Röstning pågår",
    "Genomförs",
)

# The two the view keeps off every visitor surface. A Förslag resolving to one
# of these is absent from the view but must still be visible to the ETL.
OMITTED_FROM_VISITOR = ("Avvisat utan publicering", "Ej längre listad")


@needs_database
class StatusResolutionMatchesTheView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase1b_status")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE proposal_enrichment")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (2080, %s, 'Falun', true)",
                (MUNICIPALITY,),
            )
        self.store = NeonProposalsStore(self.conn)

    # -- seeding ----------------------------------------------------------

    def add_mapping(self, raw, standardized):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                (MUNICIPALITY, raw, standardized),
            )

    def add_proposal(self, matter_id, *, raw_decision=None, voting_active=False):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision,"
                " voting_active) VALUES (%s, %s, %s, %s)",
                (MUNICIPALITY, matter_id, raw_decision, voting_active),
            )

    def delist(self, matter_id):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id,"
                " delisted_at) VALUES (%s, %s, %s) ON CONFLICT"
                " (municipality_safe_name, matter_id) DO UPDATE"
                " SET delisted_at = EXCLUDED.delisted_at",
                (MUNICIPALITY, matter_id, DELISTED_AT),
            )

    # -- reading ----------------------------------------------------------

    def view_status(self) -> dict[str, str | None]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT matter_id, standardized_decision FROM proposals_public"
            )
            return {row["matter_id"]: row["standardized_decision"] for row in cur.fetchall()}

    def store_status(self) -> dict[str, str | None]:
        return {
            row["matter_id"]: row["standardized_decision"]
            for row in self.store.list_by_municipality(MUNICIPALITY)
        }

    def assert_agree(self, *, omitted: dict[str, str | None]):
        """The two paths agree on every row the view publishes.

        `omitted` names the rows the view is expected to drop, mapped to the
        Status the store should still resolve for them — so a row silently
        vanishing from the view fails just as loudly as a mismatched Status.
        """
        view = self.view_status()
        store = self.store_status()

        self.assertEqual(
            sorted(store), sorted(set(view) | set(omitted)), "store lost or invented a row"
        )
        for matter_id, status in view.items():
            with self.subTest(matter_id=matter_id, published=True):
                self.assertEqual(store[matter_id], status)
        for matter_id, status in omitted.items():
            with self.subTest(matter_id=matter_id, published=False):
                self.assertNotIn(matter_id, view)
                self.assertEqual(store[matter_id], status)

    # -- the corpus -------------------------------------------------------

    def test_every_national_status_resolves_the_same_on_both_paths(self):
        omitted = {}
        for index, status in enumerate(NATIONAL_STATUS):
            raw = f"Rå etikett {index}"
            self.add_mapping(raw, status)
            self.add_proposal(str(index), raw_decision=raw)
            if status in OMITTED_FROM_VISITOR:
                omitted[str(index)] = status

        self.assert_agree(omitted=omitted)

    def test_the_three_visibility_cases_resolve_the_same(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        # 1. mapped
        self.add_proposal("mapped", raw_decision="Beslutad")
        # 2. the Kommun has said nothing yet — no Status, still visible
        self.add_proposal("silent")
        # 3. a label nobody mapped — no Status, and the view omits it
        self.add_proposal("unmapped", raw_decision="Aldrig mappad")

        self.assert_agree(omitted={"unmapped": None})

    def test_rostning_pagar_comes_from_voting_active_on_both_paths(self):
        """ADR 0011's rule, which lives in the view and is mirrored here."""
        self.add_proposal("open", voting_active=True)

        self.assert_agree(omitted={})
        self.assertEqual(self.store_status()["open"], "Röstning pågår")

    def test_voting_active_does_not_rescue_an_unmapped_label_on_either_path(self):
        """ADR 0011 gates the rule on `raw_decision IS NULL`, keeping 0009's
        fail-closed intact. Both paths must agree on that narrowing."""
        self.add_proposal("open-but-unmapped", raw_decision="Aldrig mappad", voting_active=True)

        self.assert_agree(omitted={"open-but-unmapped": None})

    def test_delisting_wins_over_the_mapping_on_both_paths(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("delisted", raw_decision="Beslutad")
        self.delist("delisted")

        self.assert_agree(omitted={"delisted": "Ej längre listad"})

    def test_delisting_wins_over_voting_active_on_both_paths(self):
        self.add_proposal("delisted-open", voting_active=True)
        self.delist("delisted-open")

        self.assert_agree(omitted={"delisted-open": "Ej längre listad"})

    def test_a_remap_moves_both_paths_together(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("remapped", raw_decision="Beslutad")
        self.assert_agree(omitted={})

        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE decision_mappings SET standardized_decision = 'Genomförs'"
                " WHERE raw_decision = 'Beslutad'"
            )

        self.assert_agree(omitted={})
        self.assertEqual(self.store_status()["remapped"], "Genomförs")

    def test_the_whole_matrix_at_once(self):
        """Everything above in one corpus, so no case can pass only in isolation."""
        omitted: dict[str, str | None] = {}
        for index, status in enumerate(NATIONAL_STATUS):
            raw = f"Rå etikett {index}"
            self.add_mapping(raw, status)
            self.add_proposal(f"mapped-{index}", raw_decision=raw)
            if status in OMITTED_FROM_VISITOR:
                omitted[f"mapped-{index}"] = status

        self.add_proposal("silent")
        self.add_proposal("open", voting_active=True)
        self.add_proposal("unmapped", raw_decision="Aldrig mappad")
        omitted["unmapped"] = None
        self.add_proposal("open-unmapped", raw_decision="Aldrig mappad", voting_active=True)
        omitted["open-unmapped"] = None
        self.add_proposal("delisted", raw_decision="Rå etikett 5")
        self.delist("delisted")
        omitted["delisted"] = "Ej längre listad"

        self.assert_agree(omitted=omitted)


@needs_database
class TheEtlStampIsBroaderThanTheView(unittest.TestCase):
    """The one asymmetry ADR 0011 puts in writing, pinned so it cannot drift.

    `apply_standardized_decision` stamps Röstning pågår whenever `voting_active`
    is true; the view applies that only when `raw_decision IS NULL`. Nothing
    persists the ETL's value, so the broader reading cannot publish anything —
    but if either side moves, this is where it shows.
    """

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase1b_asymmetry")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE proposal_enrichment")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (2080, %s, 'Falun', true)",
                (MUNICIPALITY,),
            )
        self.store = NeonProposalsStore(self.conn)

    def stored_status(self, matter_id):
        rows = self.store.list_by_municipality(MUNICIPALITY)
        return next(r["standardized_decision"] for r in rows if r["matter_id"] == matter_id)

    def test_they_agree_when_the_kommun_has_said_nothing(self):
        self.store.upsert(MUNICIPALITY, [{"matter_id": "1", "voting_active": True}])
        in_flight = apply_standardized_decision(
            {"voting_active": True, "raw_decision": None}, {"mappings": {}}
        )

        self.assertEqual(in_flight["standardized_decision"], "Röstning pågår")
        self.assertEqual(self.stored_status("1"), "Röstning pågår")

    def test_they_diverge_only_on_an_unmapped_label_that_is_still_open(self):
        self.store.upsert(
            MUNICIPALITY,
            [{"matter_id": "1", "raw_decision": "Aldrig mappad", "voting_active": True}],
        )
        in_flight = apply_standardized_decision(
            {"voting_active": True, "raw_decision": "Aldrig mappad"}, {"mappings": {}}
        )

        # The ETL stamps it, for its own use, and the read resolves nothing —
        # which is what keeps ADR 0009's fail-closed intact on the visitor side.
        self.assertEqual(in_flight["standardized_decision"], "Röstning pågår")
        self.assertIsNone(self.stored_status("1"))

    def test_they_agree_on_a_mapped_label_that_is_still_open(self):
        """ADR 0011: on the migrated corpus the narrowing moves no rows, because
        every voting_active Förslag with a raw_decision has a mapped one."""
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, 'Pågående', 'Röstning pågår')",
                (MUNICIPALITY,),
            )
        self.store.upsert(
            MUNICIPALITY,
            [{"matter_id": "1", "raw_decision": "Pågående", "voting_active": True}],
        )
        in_flight = apply_standardized_decision(
            {"voting_active": True, "raw_decision": "Pågående"},
            {"mappings": {"Pågående": {"standardized_decision": "Röstning pågår"}}},
        )

        self.assertEqual(in_flight["standardized_decision"], "Röstning pågår")
        self.assertEqual(self.stored_status("1"), "Röstning pågår")


if __name__ == "__main__":
    unittest.main()
