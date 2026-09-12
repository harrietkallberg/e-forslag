"""Migration 0005 against a real Postgres: Status and Utfall split (ADR 0015).

Two things are under test, and they are kept apart:

  * the constraints 0005 leaves behind, on a schema with the whole series
    applied — six Statusar only, four Utfall only, and an Utfall only beside
    Status *Beslut fattat*;
  * the rewrite of the 27 mapping rows ADR 0015 names. That needs a schema
    stopped at 0004, seeded with the rows as production holds them today, and
    only then taken through 0005 — because the rewrite is data, and data only
    exists before the migration if someone puts it there.

Opt-in (RUN_NEON_TESTS=1, on a dev branch named in NEON_BRANCH), like every
database test here (`tests/neon_test_schema.py`); CI skips it.
"""

from __future__ import annotations

import unittest
import uuid

from neon_test_schema import (
    DATABASE_URL,
    connect_to_temporary_schema,
    drop_schema,
    needs_database,
    require_dev_branch,
)

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None

MUNICIPALITY = "falun-2080"

STATUS = (
    "Röstning pågår",
    "Utredning pågår",
    "Beslut fattat",
    "Utreds ej, för få röster",
    "Avvisat utan publicering",
    "Ej längre listad",
)

UTFALL = (
    "Genomförs",
    "Genomförs delvis",
    "Tas med i framtida planering",
    "Genomförs ej",
)


@needs_database
class TheConstraintsAfter0005(unittest.TestCase):
    """What a mapping row may hold once the whole series has run."""

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("utfall_constraints")
        with cls.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (2080, %s, 'Falun', true)",
                (MUNICIPALITY,),
            )

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("DELETE FROM decision_mappings")

    def insert(self, raw, status, utfall=None):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision, utfall) VALUES (%s, %s, %s, %s)",
                (MUNICIPALITY, raw, status, utfall),
            )

    def test_beslut_fattat_takes_each_utfall_or_none(self):
        self.insert("Besvarad", "Beslut fattat")
        for index, utfall in enumerate(UTFALL):
            self.insert(f"etikett {index}", "Beslut fattat", utfall)

    def test_an_utfall_outside_the_four_is_rejected(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.insert("Bifall", "Beslut fattat", "Bifall")

    def test_the_six_statusar_are_accepted(self):
        for index, status in enumerate(STATUS):
            self.insert(f"etikett {index}", status)

    def test_genomfors_and_genomfors_ej_are_no_longer_statusar(self):
        for status in ("Genomförs", "Genomförs ej"):
            with self.subTest(status=status):
                with self.assertRaises(psycopg.errors.CheckViolation):
                    self.insert("Bifall", status)

    def test_an_utfall_beside_any_other_status_is_rejected(self):
        for status in (
            "Röstning pågår",
            "Utredning pågår",
            "Utreds ej, för få röster",
            "Avvisat utan publicering",
            "Ej längre listad",
        ):
            with self.subTest(status=status):
                with self.assertRaises(psycopg.errors.CheckViolation):
                    self.insert("Utreds", status, "Genomförs")


# ADR 0015, "Migration of the existing mappings", written out row by row: the
# raw label, the Kommuner that map it, the Status it targets today, and the
# Utfall it must carry afterwards. Copied from the ADR, not from the migration,
# so the two are checked against each other rather than against themselves.
ADR_0015_TABLE = (
    ("Genomförs delvis", ("goteborg-1480", "sundsvall-2281"), "Genomförs", "Genomförs delvis"),
    ("Genomförs delvis - beslutat av nämnd", ("kristinehamn-1781",), "Genomförs", "Genomförs delvis"),
    ("Tas med i framtida planering", ("goteborg-1480", "sundsvall-2281"), "Genomförs",
     "Tas med i framtida planering"),
    ("Genomförs inte just nu men tas vidare som underlag till nämndens kommande budgetplanering",
     ("goteborg-1480",), "Genomförs ej", "Tas med i framtida planering"),
    ("Antaget av nämnd", ("karlshamn-1082",), "Genomförs ej", "Genomförs"),
    ("Genomförs fullt ut", ("goteborg-1480",), "Genomförs", "Genomförs"),
    ("Godkänd", ("falun-2080",), "Genomförs", "Genomförs"),
    ("Genomförs", ("karlskoga-1883", "sundsvall-2281"), "Genomförs", "Genomförs"),
    ("Genomförs - beslutat av nämnd", ("kristinehamn-1781",), "Genomförs", "Genomförs"),
    ("Direkt verkställt", ("kungsor-1960",), "Genomförs", "Genomförs"),
    ("Avslutat - Bifalles", ("lerum-1441",), "Genomförs", "Genomförs"),
    ("Redan omhändertaget", ("goteborg-1480",), "Genomförs", "Genomförs"),
    ("Arkiverat - Beviljat", ("kungsor-1960",), "Genomförs", "Genomförs"),
    ("Bifall", ("pitea-2581",), "Genomförs", "Genomförs"),
    ("Genomförs ej", ("goteborg-1480", "sundsvall-2281"), "Genomförs ej", "Genomförs ej"),
    ("Genomförs inte", ("goteborg-1480",), "Genomförs ej", "Genomförs ej"),
    ("Avslag", ("are-2321", "falun-2080", "pitea-2581"), "Genomförs ej", "Genomförs ej"),
    ("Avslaget av nämnd", ("karlshamn-1082",), "Genomförs ej", "Genomförs ej"),
    ("Genomförs ej - beslutat av nämnd", ("kristinehamn-1781",), "Genomförs ej", "Genomförs ej"),
    ("Avslutat - Avslag", ("lerum-1441",), "Genomförs ej", "Genomförs ej"),
    ("Arkiverat - Avslag", ("kungsor-1960",), "Genomförs ej", "Genomförs ej"),
)

ADR_0015_ROWS = [
    (kommun, raw, today, utfall)
    for raw, kommuner, today, utfall in ADR_0015_TABLE
    for kommun in kommuner
]

# Mappings to the Statusar that stay. ADR 0015: "Mappings to the other six
# Statusar don't change."
UNTOUCHED_ROWS = [
    ("goteborg-1480", "Besvarad", "Beslut fattat"),
    ("falun-2080", "Utreds", "Utredning pågår"),
    ("falun-2080", "Avvisat", "Avvisat utan publicering"),
    ("lerum-1441", "För få röster", "Utreds ej, för få röster"),
]


@needs_database
class TheRewriteOfTheMappingRows(unittest.TestCase):
    """0005 taken from a schema holding today's rows, as production does."""

    def setUp(self):
        from migration.apply_schema import discover

        require_dev_branch(DATABASE_URL)
        self.schema = f"utfall_rewrite_{uuid.uuid4().hex[:12]}"
        self.conn = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
        migrations = discover()
        self.migration_0005 = next(m for m in migrations if m.version == "0005")
        with self.conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA "{self.schema}"')
            cur.execute(f'SET search_path TO "{self.schema}"')
            for migration in migrations:
                if migration.version < "0005":
                    cur.execute(migration.path.read_text(encoding="utf-8"))
            kommuner = sorted(
                {row[0] for row in ADR_0015_ROWS} | {row[0] for row in UNTOUCHED_ROWS}
            )
            for code, kommun in enumerate(kommuner, start=1):
                cur.execute(
                    "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                    " in_system) VALUES (%s, %s, %s, true)",
                    (code, kommun, kommun),
                )

    def tearDown(self):
        drop_schema(self.conn, self.schema)

    def seed(self, rows):
        with self.conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                rows,
            )

    def seed_today(self):
        self.seed([(kommun, raw, today) for kommun, raw, today, _ in ADR_0015_ROWS])
        self.seed(UNTOUCHED_ROWS)

    def apply_0005(self):
        with self.conn.cursor() as cur:
            cur.execute(self.migration_0005.path.read_text(encoding="utf-8"))

    def mappings(self, columns="standardized_decision"):
        with self.conn.cursor() as cur:
            cur.execute(
                f"SELECT municipality_safe_name, raw_decision, {columns} FROM decision_mappings"
            )
            return {
                (row.pop("municipality_safe_name"), row.pop("raw_decision")): tuple(row.values())
                for row in cur.fetchall()
            }

    def test_the_table_names_27_rows(self):
        # The ADR's own count, so a row dropped from the literal above is noticed.
        self.assertEqual(len(ADR_0015_ROWS), 27)

    def test_every_named_row_becomes_beslut_fattat_with_the_adr_utfall(self):
        self.seed_today()
        self.apply_0005()

        after = self.mappings("standardized_decision, utfall")
        for kommun, raw, _, utfall in ADR_0015_ROWS:
            with self.subTest(kommun=kommun, raw=raw):
                self.assertEqual(after[(kommun, raw)], ("Beslut fattat", utfall))

    def test_mappings_to_the_statusar_that_stay_do_not_change(self):
        self.seed_today()
        self.apply_0005()

        after = self.mappings("standardized_decision, utfall")
        for kommun, raw, status in UNTOUCHED_ROWS:
            with self.subTest(kommun=kommun, raw=raw):
                self.assertEqual(after[(kommun, raw)], (status, None))

    def test_a_missing_row_fails_the_migration_and_changes_nothing(self):
        kommun, raw = "karlshamn-1082", "Antaget av nämnd"
        self.seed([(k, r, t) for k, r, t, _ in ADR_0015_ROWS if (k, r) != (kommun, raw)])

        with self.assertRaises(psycopg.errors.RaiseException) as raised:
            self.apply_0005()

        self.assertIn(raw, str(raised.exception))
        self.assertIn(kommun, str(raised.exception))
        self.assertEqual(
            set(self.mappings().values()), {("Genomförs",), ("Genomförs ej",)},
            "a failed 0005 must leave every row where it was",
        )

    def test_a_named_row_no_longer_on_the_status_the_adr_saw_fails_the_migration(self):
        # Someone remapped it since the ADR was written. The ADR's Utfall was
        # decided against the old target, so the migration must not paper
        # over a newer judgement.
        self.seed_today()
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE decision_mappings SET standardized_decision = 'Beslut fattat'"
                " WHERE municipality_safe_name = 'falun-2080' AND raw_decision = 'Godkänd'"
            )

        with self.assertRaises(psycopg.errors.RaiseException) as raised:
            self.apply_0005()
        self.assertIn("Godkänd", str(raised.exception))

    def test_a_database_with_forslag_but_no_mappings_fails_the_migration(self):
        # Only a truly fresh database may skip the rewrite. One whose mappings
        # are gone has Förslag already hidden; applying 0005 there must stop,
        # not report success.
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision)"
                " VALUES ('falun-2080', '1', 'Godkänd')"
            )

        with self.assertRaises(psycopg.errors.RaiseException) as raised:
            self.apply_0005()
        self.assertIn("Godkänd", str(raised.exception))

    def test_a_row_the_table_does_not_name_still_on_an_old_status_fails_the_migration(self):
        self.seed_today()
        self.seed([("falun-2080", "Beviljat", "Genomförs")])

        with self.assertRaises(psycopg.errors.RaiseException) as raised:
            self.apply_0005()

        self.assertIn("Beviljat", str(raised.exception))
        self.assertEqual(self.mappings()[("falun-2080", "Beviljat")], ("Genomförs",))

    def visitor_rows(self):
        """(Kommun, matter_id) -> (Status, Utfall) as `proposals_public` shows it.

        Read through `to_jsonb` so the same query works on the view before
        0005, which has no `utfall` column, and after.
        """
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT municipality_safe_name, matter_id, standardized_decision,"
                " to_jsonb(p) ->> 'utfall' AS utfall FROM proposals_public p"
            )
            return {
                (row["municipality_safe_name"], row["matter_id"]):
                    (row["standardized_decision"], row["utfall"])
                for row in cur.fetchall()
            }

    def test_every_visible_forslag_stays_visible_with_the_same_or_a_finer_label(self):
        """The spec's exit check, on a corpus shaped like production: one
        Förslag per mapping row, one still open, one the Kommun is silent on."""
        self.seed_today()
        with self.conn.cursor() as cur:
            cur.execute("SELECT municipality_safe_name, raw_decision FROM decision_mappings")
            forslag = [
                (row["municipality_safe_name"], row["raw_decision"], row["raw_decision"], False)
                for row in cur.fetchall()
            ]
            forslag += [("falun-2080", "open", None, True), ("falun-2080", "silent", None, False)]
            cur.executemany(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision,"
                " voting_active) VALUES (%s, %s, %s, %s)",
                forslag,
            )

        before = self.visitor_rows()
        self.apply_0005()
        after = self.visitor_rows()

        # 27 rewritten, three untouched and visible, open, silent. Avvisat
        # utan publicering is hidden on both sides.
        self.assertEqual(len(before), 32)
        self.assertEqual(sorted(after), sorted(before), "a Förslag appeared or vanished")
        adr = {(kommun, raw): (today, utfall) for kommun, raw, today, utfall in ADR_0015_ROWS}
        for key, (status, utfall) in before.items():
            with self.subTest(key=key):
                self.assertIsNone(utfall)
                if key in adr:
                    today, new_utfall = adr[key]
                    self.assertEqual(status, today)
                    self.assertEqual(after[key], ("Beslut fattat", new_utfall))
                else:
                    self.assertEqual(after[key], (status, None))
