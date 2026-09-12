"""Mappings may only use the closed national Status set (ADR 0005)."""

import unittest

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

from etl.transform.decision_mapping import unknown_national_status, unknown_national_utfall
from jobs.check_decision_mappings import (
    _check,
    fetch_decision_mappings,
    fetch_finished_proposal_decisions,
    fetch_municipalities,
    missing_map_from_unmapped,
    unmapped_labels,
)


def missing_map(municipalities, finished_decisions, decision_mappings):
    """The two steps `_check` runs, in the order it runs them.

    The job derives `missing_decision_map` from the per-label report rather than
    from a second pass over the rows, so the column and the FAILURE lines cannot
    disagree. A `compute_missing_map` in the job used to compose these two;
    nothing in `src/` called it once `_check` needed both halves separately, so
    the composition is a helper here rather than a function production carries.
    """
    unmapped = unmapped_labels(municipalities, finished_decisions, decision_mappings)
    return missing_map_from_unmapped(municipalities, unmapped)


@needs_database
class DecisionMappingReaderTests(unittest.TestCase):
    """The three readers against a real Postgres, in a disposable schema.

    These used to test explicit pagination, because PostgREST capped a response
    at about 1,000 rows and a silent truncation here would hide an unmapped
    label. SQL has no such cap (ADR 0007), so what is left to protect is the
    filtering and the ordering — checked where they now live.
    """

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase1b_checkmap")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")

    def add_municipality(self, safe_name, code, *, in_system=True):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (%s, %s, %s, %s)",
                (code, safe_name, safe_name.title(), in_system),
            )

    def add_proposal(self, safe_name, matter_id, *, raw_decision, voting_active=False):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision,"
                " voting_active) VALUES (%s, %s, %s, %s)",
                (safe_name, matter_id, raw_decision, voting_active),
            )

    def add_mapping(self, safe_name, raw_decision, standardized="Beslut fattat"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                (safe_name, raw_decision, standardized),
            )

    def delist(self, safe_name, matter_id):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id,"
                " delisted_at) VALUES (%s, %s, now())",
                (safe_name, matter_id),
            )

    def test_readers_accept_empty_tables(self):
        self.assertEqual(fetch_municipalities(self.conn), [])
        self.assertEqual(fetch_finished_proposal_decisions(self.conn), [])
        self.assertEqual(fetch_decision_mappings(self.conn), [])

    def test_finished_proposal_reader_keeps_its_voting_and_raw_decision_filters(self):
        self.add_municipality("kommun-1", 1)
        self.add_proposal("kommun-1", "a", raw_decision="Finished municipal decision")
        self.add_proposal("kommun-1", "b", raw_decision="Still open", voting_active=True)
        self.add_proposal("kommun-1", "c", raw_decision=None)

        fetched = fetch_finished_proposal_decisions(self.conn)

        self.assertEqual(len(fetched), 1)
        self.assertEqual(fetched[0]["raw_decision"], "Finished municipal decision")

    def test_finished_proposal_reader_skips_a_delisted_forslag(self):
        """Delisting wins over the mapping join, so it is not a coverage gap.

        `proposals_public` resolves `delisted_at` first (ADR 0008, and ADR 0011
        again: "Delisting still wins"), so a delisted Förslag is off every
        visitor surface whatever its raw label maps to — mapping the label would
        not bring it back. Counting it as unmapped was harmless while this job
        only printed a warning; now that an unmapped label fails the run, it
        would fail every night over a Kommun where nothing is wrong. On the
        migrated corpus that is exactly falun-2080, whose 22 delisted Förslag
        carry `raw_decision = 'Ej längre listad'`.
        """
        self.add_municipality("kommun-1", 1)
        self.add_proposal("kommun-1", "a", raw_decision="Aldrig mappad")
        self.add_proposal("kommun-1", "b", raw_decision="Ej längre listad")
        self.delist("kommun-1", "b")

        fetched = fetch_finished_proposal_decisions(self.conn)

        self.assertEqual([row["raw_decision"] for row in fetched], ["Aldrig mappad"])

    def test_municipality_reader_returns_every_kommun_in_safe_name_order(self):
        self.add_municipality("gavle-2180", 2180)
        self.add_municipality("falun-2080", 2080, in_system=False)

        fetched = fetch_municipalities(self.conn)

        self.assertEqual(
            [row["safe_name"] for row in fetched], ["falun-2080", "gavle-2180"]
        )
        self.assertFalse(fetched[0]["in_system"])

    def test_mapping_reader_returns_the_pair_its_status_its_utfall_and_its_note(self):
        self.add_municipality("kommun-1", 1)
        self.add_mapping("kommun-1", "Beslutad", "Beslut fattat")

        self.assertEqual(
            fetch_decision_mappings(self.conn),
            [
                {
                    "municipality_safe_name": "kommun-1",
                    "raw_decision": "Beslutad",
                    "standardized_decision": "Beslut fattat",
                    # ADR 0015: the read feeds the backup and the Utfall check.
                    "utfall": None,
                    # Migration 0007: the "behöver nytt värde" note rides the same
                    # read, because the backup is its only off-platform copy.
                    # This job ignores it.
                    "needs_new_value_note": None,
                }
            ],
        )

    def test_the_readers_feed_the_missing_map_end_to_end(self):
        self.add_municipality("covered-kommun", 1)
        self.add_municipality("late-kommun", 2)
        self.add_proposal("covered-kommun", "a", raw_decision="Beslutad")
        self.add_proposal("late-kommun", "b", raw_decision="Aldrig mappad")
        self.add_mapping("covered-kommun", "Beslutad")

        missing = missing_map(
            fetch_municipalities(self.conn),
            fetch_finished_proposal_decisions(self.conn),
            fetch_decision_mappings(self.conn),
        )

        self.assertFalse(missing["covered-kommun"])
        self.assertTrue(missing["late-kommun"])


class MissingDecisionMapFlagTests(unittest.TestCase):
    def test_disconnected_kommun_is_never_flagged_for_an_unmapped_decision(self):
        missing = missing_map(
            [{"safe_name": "disconnected-kommun", "in_system": False}],
            [
                {
                    "municipality_safe_name": "disconnected-kommun",
                    "raw_decision": "Unmapped decision",
                }
            ],
            [],
        )

        self.assertFalse(missing["disconnected-kommun"])

    def test_a_mapping_for_the_kommun_clears_the_flag(self):
        missing = missing_map(
            [{"safe_name": "covered-kommun", "in_system": True}],
            [
                {
                    "municipality_safe_name": "covered-kommun",
                    "raw_decision": "Beslutad",
                }
            ],
            [{"municipality_safe_name": "covered-kommun", "raw_decision": "Beslutad"}],
        )

        self.assertFalse(missing["covered-kommun"])

    def test_another_kommuns_mapping_does_not_cover_this_one(self):
        missing = missing_map(
            [{"safe_name": "late-kommun", "in_system": True}],
            [{"municipality_safe_name": "late-kommun", "raw_decision": "Beslutad"}],
            [{"municipality_safe_name": "other-kommun", "raw_decision": "Beslutad"}],
        )

        self.assertTrue(missing["late-kommun"])


class UnmappedLabelsTests(unittest.TestCase):
    """An unmapped label is an outage for the Förslag carrying it (ADR 0009).

    `missing_map_from_unmapped` reduces this to the yes/no per Kommun that the
    `missing_decision_map` column stores. Failing the run needs more than that:
    a run that goes red has to say which label, in which Kommun, and how many
    Förslag stopped reaching visitors because of it. (The reduction agreeing
    with this report is not tested — it *is* the reduction, and asserting a
    function agrees with its own definition asserts nothing. What matters is
    that `_check` derives one from the other, which the DB-backed tests below
    exercise through `_check` itself.)
    """

    def test_counts_the_forslag_each_unmapped_label_hides(self):
        unmapped = unmapped_labels(
            [{"safe_name": "late-kommun", "in_system": True}],
            [
                {"municipality_safe_name": "late-kommun", "raw_decision": "Beslutad"},
                {"municipality_safe_name": "late-kommun", "raw_decision": "Beslutad"},
                {"municipality_safe_name": "late-kommun", "raw_decision": "Avvisat"},
            ],
            [],
        )

        self.assertEqual(unmapped, {"late-kommun": {"Avvisat": 1, "Beslutad": 2}})

    def test_a_mapped_label_hides_nothing_and_leaves_no_entry(self):
        unmapped = unmapped_labels(
            [{"safe_name": "covered-kommun", "in_system": True}],
            [
                {"municipality_safe_name": "covered-kommun", "raw_decision": "Beslutad"},
            ],
            [
                {
                    "municipality_safe_name": "covered-kommun",
                    "raw_decision": "Beslutad",
                }
            ],
        )

        self.assertEqual(unmapped, {})

    def test_a_disconnected_kommun_shows_no_visitors_anything_to_hide(self):
        unmapped = unmapped_labels(
            [{"safe_name": "disconnected-kommun", "in_system": False}],
            [
                {
                    "municipality_safe_name": "disconnected-kommun",
                    "raw_decision": "Beslutad",
                }
            ],
            [],
        )

        self.assertEqual(unmapped, {})


@needs_database
class FailOnUnmappedLabelsTests(unittest.TestCase):
    """ADR 0009 reversed the failure direction: the run has to go red.

    Before, an unmapped label was a cosmetic gap and the job printed a warning
    unless someone remembered `--fail-on-missing` — which the scheduled workflow
    never passed. Under ADR 0009 the same gap hides those Förslag from every
    visitor surface, so a green run would be reporting an outage as health.
    """

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase4_checkmap")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")

    def add_municipality(self, safe_name, code, *, in_system=True):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (%s, %s, %s, %s)",
                (code, safe_name, safe_name.title(), in_system),
            )

    def add_proposal(self, safe_name, matter_id, *, raw_decision):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, raw_decision,"
                " voting_active) VALUES (%s, %s, %s, false)",
                (safe_name, matter_id, raw_decision),
            )

    def add_mapping(self, safe_name, raw_decision, standardized="Beslut fattat"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                (safe_name, raw_decision, standardized),
            )

    def flag_of(self, safe_name):
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT missing_decision_map FROM municipalities WHERE safe_name = %s",
                (safe_name,),
            )
            return cur.fetchone()["missing_decision_map"]

    def test_an_unmapped_label_fails_the_run_without_being_asked_to(self):
        self.add_municipality("late-kommun", 1)
        self.add_proposal("late-kommun", "a", raw_decision="Aldrig mappad")

        with self.assertRaises(SystemExit) as raised:
            _check(self.conn, report_only=False)

        self.assertNotEqual(raised.exception.code, 0)
        self.assertTrue(self.flag_of("late-kommun"))

    def test_a_status_outside_the_national_set_cannot_be_stored_at_all(self):
        # The other half of the failure — a mapping onto a Status outside the
        # closed set (ADR 0005) — is unreachable from here: Phase 0 put a check
        # constraint on the column, so the row never lands. `_check` still
        # reports it, because the constraint is the schema's promise and the
        # job's job is not to assume it. Pinned so a later relaxation of the
        # constraint shows up as this test failing rather than as silence.
        self.add_municipality("kommun-1", 1)
        with self.assertRaises(Exception):
            self.add_mapping("kommun-1", "Beslutad", "Avslag")

    def test_full_coverage_stays_green_and_clears_the_flag(self):
        self.add_municipality("covered-kommun", 1)
        self.add_proposal("covered-kommun", "a", raw_decision="Beslutad")
        self.add_mapping("covered-kommun", "Beslutad")

        _check(self.conn, report_only=False)

        self.assertFalse(self.flag_of("covered-kommun"))

    def test_report_only_still_records_the_gap_without_failing(self):
        self.add_municipality("late-kommun", 1)
        self.add_proposal("late-kommun", "a", raw_decision="Aldrig mappad")

        _check(self.conn, report_only=True)

        self.assertTrue(self.flag_of("late-kommun"))


class UnknownNationalStatusTests(unittest.TestCase):
    def test_flags_standardized_decision_outside_the_eight(self):
        unknown = unknown_national_status(
            [
                {
                    "municipality_safe_name": "falun",
                    "raw_decision": "Avslag",
                    "standardized_decision": "Avslag",
                }
            ]
        )
        self.assertEqual(unknown, {"Avslag"})

    def test_accepts_the_six_CONTEXT_Status_names(self):
        unknown = unknown_national_status(
            [
                {"standardized_decision": "Avvisat utan publicering"},
                {"standardized_decision": "Utreds ej, för få röster"},
                {"standardized_decision": "Ej längre listad"},
                {"standardized_decision": "Utredning pågår"},
                {"standardized_decision": "Beslut fattat"},
                {"standardized_decision": "Röstning pågår"},
            ]
        )
        self.assertEqual(unknown, set())


class UnknownNationalUtfallTests(unittest.TestCase):
    """The same tripwire as for Status, on ADR 0015's other closed set."""

    def test_flags_an_utfall_outside_the_four(self):
        unknown = unknown_national_utfall(
            [
                {"standardized_decision": "Beslut fattat", "utfall": "Bifall"},
                {"standardized_decision": "Beslut fattat", "utfall": "Genomförs"},
            ]
        )
        self.assertEqual(unknown, {"Bifall"})

    def test_accepts_the_four_CONTEXT_Utfall_names_and_none(self):
        unknown = unknown_national_utfall(
            [
                {"standardized_decision": "Beslut fattat", "utfall": "Genomförs"},
                {"standardized_decision": "Beslut fattat", "utfall": "Genomförs delvis"},
                {"standardized_decision": "Beslut fattat", "utfall": "Tas med i framtida planering"},
                {"standardized_decision": "Beslut fattat", "utfall": "Genomförs ej"},
                {"standardized_decision": "Beslut fattat", "utfall": None},
                {"standardized_decision": "Utredning pågår"},
            ]
        )
        self.assertEqual(unknown, set())


if __name__ == "__main__":
    unittest.main()
