"""`proposals_public` against a real Postgres, in a throwaway schema.

The whole of ADR 0009 lives in this view, so it is tested where it runs rather
than re-implemented in Python. Each test applies the committed migration into a
disposable schema, seeds a handful of rows and reads the view back.

Skipped when DATABASE_URL_UNPOOLED is absent, which is the case in CI — the
Neon branch credentials are gitignored and this suite must not need them to pass.
"""

from __future__ import annotations

import os
import unittest
import uuid

from migration.neon_connection import direct_url, guard_not_production, load_env

load_env()

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None

DATABASE_URL = os.environ.get("DATABASE_URL_UNPOOLED")

OMITTED_FROM_VISITOR = ("Avvisat utan publicering", "Ej längre listad")


@unittest.skipIf(
    psycopg is None or not DATABASE_URL,
    "needs psycopg and DATABASE_URL_UNPOOLED (a Neon dev branch)",
)
class ProposalsPublicView(unittest.TestCase):
    """Three Status cases, kept apart: mapped, unmapped, and NULL raw_decision."""

    @classmethod
    def setUpClass(cls):
        from migration.apply_schema import migrations_dir

        url = direct_url()
        guard_not_production(url)
        cls.schema = f"phase0_test_{uuid.uuid4().hex[:12]}"
        cls.conn = psycopg.connect(url)
        sql = (migrations_dir() / "0001_initial_schema.sql").read_text(encoding="utf-8")
        with cls.conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA "{cls.schema}"')
            cur.execute(f'SET search_path TO "{cls.schema}"')
            cur.execute(sql)
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute(f'DROP SCHEMA IF EXISTS "{cls.schema}" CASCADE')
        cls.conn.commit()
        cls.conn.close()

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE proposal_enrichment")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name, in_system)"
                " VALUES (2080, 'falun-2080', 'Falun', true)"
            )
        self.conn.commit()

    # -- helpers ----------------------------------------------------------

    def add_mapping(self, raw, standardized):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision, standardized_decision)"
                " VALUES ('falun-2080', %s, %s)",
                (raw, standardized),
            )
        self.conn.commit()

    def add_proposal(self, matter_id, *, raw_decision=None, voting_active=False, title="t"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title, raw_decision, voting_active)"
                " VALUES ('falun-2080', %s, %s, %s, %s)",
                (matter_id, title, raw_decision, voting_active),
            )
        self.conn.commit()

    def delist(self, matter_id, when="2026-01-01T00:00:00+00:00"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id, delisted_at)"
                " VALUES ('falun-2080', %s, %s)"
                " ON CONFLICT (municipality_safe_name, matter_id) DO UPDATE SET delisted_at = EXCLUDED.delisted_at",
                (matter_id, when),
            )
        self.conn.commit()

    def view(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("SELECT matter_id, standardized_decision FROM proposals_public ORDER BY matter_id")
            return {row[0]: row[1] for row in cur.fetchall()}

    # -- case 1: a mapped raw_decision ------------------------------------

    def test_mapped_raw_decision_resolves_to_its_national_status(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad")
        self.assertEqual(self.view(), {"1": "Beslut fattat"})

    def test_a_remap_takes_effect_on_the_next_read(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad")
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE decision_mappings SET standardized_decision = 'Genomförs'"
                " WHERE raw_decision = 'Beslutad'"
            )
        self.conn.commit()
        self.assertEqual(self.view(), {"1": "Genomförs"})

    def test_mapping_to_an_omitted_status_hides_the_forslag(self):
        for status in OMITTED_FROM_VISITOR:
            with self.subTest(status=status):
                self.setUp()
                self.add_mapping("Avvisat", status)
                self.add_proposal("1", raw_decision="Avvisat")
                self.assertEqual(self.view(), {})

    def test_removing_a_mapping_hides_the_forslag_rather_than_leaving_it_stale(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad")
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM decision_mappings")
        self.conn.commit()
        self.assertEqual(self.view(), {})

    # -- case 2: an unmapped raw_decision fails closed ---------------------

    def test_unmapped_raw_decision_is_omitted(self):
        self.add_proposal("1", raw_decision="Arkiverad - Bereds ej")
        self.assertEqual(self.view(), {})

    def test_an_unmapped_label_does_not_hide_its_neighbours(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad")
        self.add_proposal("2", raw_decision="Arkiverad - Bereds ej")
        self.assertEqual(self.view(), {"1": "Beslut fattat"})

    def test_a_mapping_in_another_kommun_does_not_leak_across(self):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name, in_system)"
                " VALUES (1480, 'goteborg-1480', 'Göteborg', true)"
            )
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision, standardized_decision)"
                " VALUES ('goteborg-1480', 'Beslutad', 'Beslut fattat')"
            )
        self.conn.commit()
        self.add_proposal("1", raw_decision="Beslutad")
        self.assertEqual(self.view(), {})

    # -- case 3: NULL raw_decision stays visible ---------------------------

    def test_null_raw_decision_stays_visible_with_no_status(self):
        self.add_proposal("1", raw_decision=None, voting_active=False)
        self.assertEqual(self.view(), {"1": None})

    def test_null_raw_decision_is_not_the_same_case_as_unmapped(self):
        self.add_proposal("1", raw_decision=None)
        self.add_proposal("2", raw_decision="Arkiverad - Bereds ej")
        self.assertEqual(self.view(), {"1": None})

    def test_an_empty_string_raw_decision_is_a_label_like_any_other(self):
        # Production uses '' as a real mapped label in several Kommuner; it is
        # not the same thing as NULL and must not be treated as "nothing said".
        self.add_proposal("1", raw_decision="")
        self.assertEqual(self.view(), {})
        self.add_mapping("", "Röstning pågår")
        self.assertEqual(self.view(), {"1": "Röstning pågår"})

    # -- still open for voting --------------------------------------------

    def test_an_open_forslag_with_no_raw_decision_is_rostning_pagar(self):
        # Aktivt förslag is exactly Status Röstning pågår (ADR 0005), and a
        # still-open Förslag has no raw_decision to look up.
        self.add_proposal("1", raw_decision=None, voting_active=True)
        self.assertEqual(self.view(), {"1": "Röstning pågår"})

    def test_a_mapped_label_wins_over_voting_active(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad", voting_active=True)
        self.assertEqual(self.view(), {"1": "Beslut fattat"})

    def test_voting_active_does_not_rescue_an_unmapped_label(self):
        self.add_proposal("1", raw_decision="Arkiverad - Bereds ej", voting_active=True)
        self.assertEqual(self.view(), {})

    # -- delisting (ADR 0002 as amended by ADR 0008) ------------------------

    def test_delisted_with_no_status_becomes_ej_langre_listad_and_is_omitted(self):
        self.add_proposal("1", raw_decision=None)
        self.delist("1")
        self.assertEqual(self.view(), {})

    def test_delisting_overrides_a_leftover_rostning_pagar(self):
        self.add_proposal("1", raw_decision=None, voting_active=True)
        self.delist("1")
        self.assertEqual(self.view(), {})

    def test_delisting_wins_over_a_later_mapping_of_the_raw_label(self):
        # The republish hole. Reconcile delists a Förslag whose raw label was
        # unmapped at the time; an operator maps that label to a visible Status
        # months later. Recomputing ADR 0002's precedence on read would put the
        # Förslag back on visitor surfaces. delisted_at is a determination, so
        # it does not.
        self.add_proposal("1", raw_decision="Beslutad")
        self.delist("1")
        self.assertEqual(self.view(), {})
        self.add_mapping("Beslutad", "Beslut fattat")
        self.assertEqual(self.view(), {})

    def test_a_leftover_avslutat_status_is_kept_by_not_delisting_it(self):
        # ADR 0002's "leftover Status already other → keep existing Status" is
        # expressed in the write: reconcile leaves delisted_at NULL, so the
        # Förslag keeps the Status its label maps to.
        self.add_mapping("Beslutad", "Beslut fattat")
        self.add_proposal("1", raw_decision="Beslutad")
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id,"
                " last_seen_in_active_feed_at) VALUES ('falun-2080', '1', now())"
            )
        self.conn.commit()
        self.assertEqual(self.view(), {"1": "Beslut fattat"})

    def test_enrichment_without_delisting_changes_nothing(self):
        self.add_proposal("1", raw_decision=None)
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id, amne,"
                " last_seen_in_active_feed_at) VALUES ('falun-2080', '1', 'park', now())"
            )
        self.conn.commit()
        self.assertEqual(self.view(), {"1": None})

    # -- the public shape ---------------------------------------------------

    def test_exposes_the_public_field_names_and_no_derived_internals(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = %s AND table_name = 'proposals_public'",
                (self.schema,),
            )
            columns = {row[0] for row in cur.fetchall()}
        self.assertEqual(
            columns,
            {
                "id", "municipality_safe_name", "matter_id", "title", "description",
                "summary", "concerns", "send_to", "end_date", "votes", "raw_decision",
                "standardized_decision", "voting_active", "updated_at", "rostlank",
                "amne", "public_summary", "files",
            },
        )

    def test_progress_num_is_nowhere_in_the_schema(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "SELECT table_name, column_name FROM information_schema.columns"
                " WHERE table_schema = %s AND column_name = 'progress_num'",
                (self.schema,),
            )
            self.assertEqual(cur.fetchall(), [])

    def test_standardized_decision_is_not_stored_on_proposals(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = %s AND table_name = 'proposals'"
                " AND column_name = 'standardized_decision'",
                (self.schema,),
            )
            self.assertEqual(cur.fetchall(), [])

    def test_amne_and_public_summary_come_from_enrichment(self):
        self.add_proposal("1", raw_decision=None)
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id, amne, public_summary)"
                " VALUES ('falun-2080', '1', 'park', 'Kort sammanfattning.')"
            )
            self.conn.commit()
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("SELECT amne, public_summary FROM proposals_public WHERE matter_id = '1'")
            self.assertEqual(cur.fetchone(), ("park", "Kort sammanfattning."))


@unittest.skipIf(
    psycopg is None or not DATABASE_URL,
    "needs psycopg and DATABASE_URL_UNPOOLED (a Neon dev branch)",
)
class SchemaConstraints(unittest.TestCase):
    """The closed national Status set, and updated_at, enforced by the database."""

    @classmethod
    def setUpClass(cls):
        from migration.apply_schema import migrations_dir

        url = direct_url()
        guard_not_production(url)
        cls.schema = f"phase0_test_{uuid.uuid4().hex[:12]}"
        cls.conn = psycopg.connect(url)
        sql = (migrations_dir() / "0001_initial_schema.sql").read_text(encoding="utf-8")
        with cls.conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA "{cls.schema}"')
            cur.execute(f'SET search_path TO "{cls.schema}"')
            cur.execute(sql)
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name)"
                " VALUES (2080, 'falun-2080', 'Falun')"
            )
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute(f'DROP SCHEMA IF EXISTS "{cls.schema}" CASCADE')
        cls.conn.commit()
        cls.conn.close()

    def test_a_status_outside_the_national_set_is_rejected(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            with self.conn.cursor() as cur:
                cur.execute(f'SET search_path TO "{self.schema}"')
                cur.execute(
                    "INSERT INTO decision_mappings (municipality_safe_name, raw_decision, standardized_decision)"
                    " VALUES ('falun-2080', 'Avslag', 'Avslag')"
                )
        self.conn.rollback()

    def test_every_national_status_is_accepted(self):
        national = (
            "Avvisat utan publicering", "Utreds ej, för få röster", "Ej längre listad",
            "Genomförs ej", "Utredning pågår", "Beslut fattat", "Röstning pågår", "Genomförs",
        )
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            for i, status in enumerate(national):
                cur.execute(
                    "INSERT INTO decision_mappings (municipality_safe_name, raw_decision, standardized_decision)"
                    " VALUES ('falun-2080', %s, %s)",
                    (f"label-{i}", status),
                )
            cur.execute("DELETE FROM decision_mappings")
        self.conn.commit()

    def test_updated_at_is_stamped_by_the_database_on_update(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title, updated_at)"
                " VALUES ('falun-2080', 'u1', 'a', '2020-01-01T00:00:00+00:00') RETURNING updated_at"
            )
            before = cur.fetchone()[0]
            cur.execute("UPDATE proposals SET votes = 1 WHERE matter_id = 'u1' RETURNING updated_at")
            after = cur.fetchone()[0]
            cur.execute("DELETE FROM proposals WHERE matter_id = 'u1'")
        self.conn.commit()
        self.assertEqual(before.year, 2020)
        self.assertGreater(after, before)

    def test_an_explicit_updated_at_is_honoured(self):
        # The data migration carries Supabase's timestamps across; the trigger
        # must not overwrite a value the writer set on purpose.
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title)"
                " VALUES ('falun-2080', 'u2', 'a')"
            )
            cur.execute(
                "UPDATE proposals SET votes = 1, updated_at = '2019-05-05T00:00:00+00:00'"
                " WHERE matter_id = 'u2' RETURNING updated_at"
            )
            after = cur.fetchone()[0]
            cur.execute("DELETE FROM proposals WHERE matter_id = 'u2'")
        self.conn.commit()
        self.assertEqual(after.year, 2019)

    def test_the_natural_key_is_unique(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title)"
                " VALUES ('falun-2080', 'dup', 'a')"
            )
            with self.assertRaises(psycopg.errors.UniqueViolation):
                cur.execute(
                    "INSERT INTO proposals (municipality_safe_name, matter_id, title)"
                    " VALUES ('falun-2080', 'dup', 'b')"
                )
        self.conn.rollback()

    def test_enrichment_survives_deleting_its_proposal(self):
        # ADR 0008: a full re-ingest must not be able to damage derived data.
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title)"
                " VALUES ('falun-2080', 'e1', 'a')"
            )
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id, amne)"
                " VALUES ('falun-2080', 'e1', 'park')"
            )
            cur.execute("DELETE FROM proposals WHERE matter_id = 'e1'")
            cur.execute("SELECT amne FROM proposal_enrichment WHERE matter_id = 'e1'")
            self.assertEqual(cur.fetchone(), ("park",))
            cur.execute("DELETE FROM proposal_enrichment WHERE matter_id = 'e1'")
        self.conn.commit()

    def test_dropped_tables_and_functions_are_absent(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute(
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = %s AND table_name IN ('liked_proposals', 'user_proposals')",
                (self.schema,),
            )
            self.assertEqual(cur.fetchall(), [])
            cur.execute(
                "SELECT routine_name FROM information_schema.routines"
                " WHERE routine_schema = %s"
                " AND routine_name IN ('has_embedding', 'apply_ops_decision_mapping')",
                (self.schema,),
            )
            self.assertEqual(cur.fetchall(), [])
        self.conn.rollback()


if __name__ == "__main__":
    unittest.main()
