"""The two backups have to be *in the repo*, and their diffs have to mean something.

decision_mappings and each Kommun's feed configuration are the two things in
this system that cannot be re-derived from a source, and ADR 0009 made the
first of them load-bearing: losing it hides 5,847 of 7,579 Förslag. Neon's free
plan retains six hours of history, so the recovery story is the committed copy.

Both scripts had promised that copy in their docstrings and never produced one,
because they wrote into gitignored `backend/data/`. That is the failure these
tests are shaped around: the output path being tracked is the feature, and a
diff that shows a mapping change rather than a fresh timestamp is what makes
the trail usable.
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from jobs.reference_backup import run_backup, save_backup, write_backup
from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database
from repo_paths import REPOSITORY, SCRIPTS_DIR


def load_script(name: str):
    """Import one entry point out of `backend/scripts/` by path.

    `backend/scripts/` is a directory of entry points, not a package —
    `pip install -e .` publishes `etl`, `jobs` and `migration`, not `scripts` —
    so there is no import path to these two files. Putting the directory on
    `sys.path` from `tests/conftest.py` was the old answer, and it shadowed
    every module sharing a name with a file in there, for the whole suite, to
    serve this one test module. Reaching in from here is the same reach, scoped
    to the only place that makes it.

    What the two scripts share lives in `jobs.reference_backup`, which is
    published properly, so nothing here has to arrange their imports.
    """
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"scripts.{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mappings_backup = load_script("backup_decision_mappings")
urls_backup = load_script("backup_municipality_urls")


def is_gitignored(path: Path) -> bool:
    completed = subprocess.run(
        ["git", "check-ignore", "-q", str(path)],
        cwd=REPOSITORY,
        capture_output=True,
    )
    if completed.returncode not in (0, 1):
        raise unittest.SkipTest(f"git check-ignore unavailable: {completed.stderr!r}")
    return completed.returncode == 0


class OneBackupShapeForBothExportsTests(unittest.TestCase):
    """Both exports run the same read-guard-write-report, from one place.

    They used to hold their own copy of it, plus — for the mappings — a
    byte-identical copy of `jobs.check_decision_mappings`'s SELECT, down to the
    `ORDER BY` and the function name. Two copies of a thing is one place to fix
    and one place to forget, and the one that gets forgotten fails at 08:00 UTC
    rather than here.
    """

    def test_the_job_and_the_backup_run_the_very_same_mapping_read(self):
        from jobs import check_decision_mappings

        self.assertIs(
            mappings_backup.fetch_decision_mappings,
            check_decision_mappings.fetch_decision_mappings,
        )

    def test_both_exports_go_through_the_shared_run(self):
        for module in (mappings_backup, urls_backup):
            with self.subTest(module=module.__name__):
                self.assertIs(module.run_backup, run_backup)

    def test_an_empty_read_fails_the_run_and_leaves_the_backup_alone(self):
        # The guard is the whole reason this is a shared function rather than a
        # convention: an empty read is a broken connection far more often than
        # an emptied table, and overwriting the only off-platform copy of
        # unrecoverable data with `{}` is the loss these backups exist to stop.
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "backup.json"
            output_path.write_text('{"kept": true}\n', encoding="utf-8")

            with self.assertRaises(SystemExit) as raised:
                save_backup(
                    [],
                    build_backup=lambda rows: {"overwritten": True},
                    output_path=output_path,
                    empty_read_message="came back empty",
                    describe=lambda backup: "unreachable",
                )

            self.assertIn("came back empty", str(raised.exception))
            self.assertEqual(output_path.read_text(encoding="utf-8"), '{"kept": true}\n')


class BackupsAreCommittableTests(unittest.TestCase):
    def test_neither_backup_writes_somewhere_git_would_ignore(self):
        for output_path in (mappings_backup.OUTPUT_PATH, urls_backup.OUTPUT_PATH):
            with self.subTest(output_path=output_path):
                self.assertFalse(
                    is_gitignored(output_path),
                    f"{output_path} is gitignored, so the scheduled workflow would"
                    " commit nothing and the off-platform copy would not exist —"
                    " which is exactly how backend/data/ failed.",
                )

    def test_both_backups_are_committed_and_parse(self):
        for output_path in (mappings_backup.OUTPUT_PATH, urls_backup.OUTPUT_PATH):
            with self.subTest(output_path=output_path):
                self.assertTrue(output_path.exists(), f"{output_path} is missing")
                json.loads(output_path.read_text(encoding="utf-8"))


class DecisionMappingBackupTests(unittest.TestCase):
    ROWS = [
        {
            "municipality_safe_name": "falun-2080",
            "raw_decision": "Avslag",
            "standardized_decision": "Beslut fattat",
            "utfall": "Genomförs ej",
            "needs_new_value_note": None,
        },
        {
            "municipality_safe_name": "falun-2080",
            "raw_decision": "Utreds",
            "standardized_decision": "Utredning pågår",
            "utfall": None,
            "needs_new_value_note": "Kommunen skiljer på utreds och bereds",
        },
        {
            "municipality_safe_name": "gavle-2180",
            "raw_decision": "Besvarad",
            "standardized_decision": "Beslut fattat",
            "utfall": None,
            "needs_new_value_note": None,
        },
    ]

    def test_a_mapping_records_its_status_its_utfall_and_its_flag(self):
        # One row carries a raw label's whole meaning (ADR 0015), so the only
        # off-platform copy (ADR 0009) must too: a restore from this file has
        # to put back "Beslut fattat + Genomförs ej", not just "Beslut fattat",
        # and a "behöver nytt värde" note (migration 0007) with the row it is
        # about. The note is written even when null, like the Utfall, so every
        # value has one shape and a diff shows only real changes.
        backup = mappings_backup.build_backup(self.ROWS)

        self.assertEqual(
            backup,
            {
                "municipality_decision_mappings": {
                    "falun-2080": {
                        "Avslag": {
                            "standardized_decision": "Beslut fattat",
                            "utfall": "Genomförs ej",
                            "needs_new_value_note": None,
                        },
                        "Utreds": {
                            "standardized_decision": "Utredning pågår",
                            "utfall": None,
                            "needs_new_value_note": "Kommunen skiljer på utreds och bereds",
                        },
                    },
                    "gavle-2180": {
                        "Besvarad": {
                            "standardized_decision": "Beslut fattat",
                            "utfall": None,
                            "needs_new_value_note": None,
                        },
                    },
                }
            },
        )

    def test_progress_num_is_neither_read_nor_written(self):
        # ADR 0009 dropped the column. The script used to SELECT it and write it
        # into every value, which would now fail the read and, if it did not,
        # would put a value nothing owns into the recovery file.
        backup = mappings_backup.build_backup(
            [{**self.ROWS[0], "progress_num": 4}]
        )

        self.assertNotIn("progress_num", json.dumps(backup, ensure_ascii=False))
        for function in (
            mappings_backup.fetch_decision_mappings,
            mappings_backup.build_backup,
        ):
            with self.subTest(function=function.__name__):
                self.assertNotIn(
                    "progress_num",
                    inspect.getsource(function),
                    "still names a column the schema does not have",
                )

    def test_the_same_mappings_serialize_byte_for_byte_the_same(self):
        # No generated_at, no dict-ordering drift. A daily run that changed the
        # file regardless would bury real mapping changes in noise commits.
        first = self.write_to_temp("first.json", self.ROWS)
        second = self.write_to_temp("second.json", list(reversed(self.ROWS)))

        self.assertEqual(first, second)
        self.assertTrue(first.endswith("\n"))
        self.assertNotIn("generated_at", first)

    def write_to_temp(self, name: str, rows: list[dict]) -> str:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / name
            write_backup(mappings_backup.build_backup(rows), path)
            return path.read_text(encoding="utf-8")


class MunicipalityUrlBackupTests(unittest.TestCase):
    def test_service_number_comes_from_the_active_feed_then_the_archive(self):
        self.assertEqual(
            urls_backup.extract_service_number(
                {"active_url": "https://sjalvservice.gavle.se/forslag/activedata/1274"}
            ),
            "1274",
        )
        self.assertEqual(
            urls_backup.extract_service_number(
                {
                    "active_url": None,
                    "archived_url": "https://x.se/forslag/archiveddata/99",
                }
            ),
            "99",
        )
        self.assertIsNone(urls_backup.extract_service_number({"active_url": "https://x.se"}))

    def test_goteborg_is_recorded_as_the_api_provider_with_no_base_url(self):
        backup = urls_backup.build_backup(
            [
                {
                    "safe_name": "goteborg-1480",
                    "proper_name": "Göteborg",
                    "base_url": "https://goteborg.se",
                    "active_url": None,
                    "voting_threshold": 200,
                    "voting_threshold_manually_verified": True,
                }
            ]
        )

        goteborg = backup["municipalities"]["goteborg-1480"]
        self.assertEqual(goteborg["provider"], "api")
        self.assertIsNone(goteborg["base_url"])
        self.assertIsNone(goteborg["service_number"])
        self.assertEqual(backup["unresolved_safe_names"], [])

    def test_a_kommun_with_no_extractable_service_number_is_called_out(self):
        backup = urls_backup.build_backup(
            [
                {
                    "safe_name": "falun-2080",
                    "proper_name": "Falun",
                    "base_url": "https://falun.se/forslag",
                    "active_url": "https://falun.se/nothing-numeric",
                    "voting_threshold": None,
                    "voting_threshold_manually_verified": False,
                }
            ]
        )

        self.assertEqual(backup["unresolved_safe_names"], ["falun-2080"])
        self.assertIsNone(backup["municipalities"]["falun-2080"]["service_number"])


@needs_database
class BackupReadersAgainstNeonTests(unittest.TestCase):
    """The reads are the half that moved off supabase-py (ADR 0007)."""

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase4_backups")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")

    def add_municipality(self, safe_name, code, *, in_system=True, active_url=None):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system, active_url) VALUES (%s, %s, %s, %s, %s)",
                (code, safe_name, safe_name.title(), in_system, active_url),
            )

    def test_the_mapping_read_returns_each_rows_status_utfall_and_note_in_a_stable_order(self):
        self.add_municipality("falun-2080", 2080)
        with self.conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision, utfall, needs_new_value_note)"
                " VALUES (%s, %s, %s, %s, %s)",
                [
                    ("falun-2080", "Godkänd", "Beslut fattat", "Genomförs", None),
                    ("falun-2080", "Avslag", "Beslut fattat", "Genomförs ej", None),
                    ("falun-2080", "Besvarad", "Beslut fattat", None, "Ingen Utfall passar"),
                ],
            )

        rows = mappings_backup.fetch_decision_mappings(self.conn)

        self.assertEqual(
            [
                (
                    row["raw_decision"],
                    row["standardized_decision"],
                    row["utfall"],
                    row["needs_new_value_note"],
                )
                for row in rows
            ],
            [
                ("Avslag", "Beslut fattat", "Genomförs ej", None),
                ("Besvarad", "Beslut fattat", None, "Ingen Utfall passar"),
                ("Godkänd", "Beslut fattat", "Genomförs", None),
            ],
        )
        self.assertNotIn("progress_num", rows[0])

    def test_the_municipality_read_covers_ansluten_kommuner_only(self):
        self.add_municipality(
            "gavle-2180", 2180, active_url="https://x.se/forslag/activedata/1274"
        )
        self.add_municipality("falun-2080", 2080, in_system=False)

        rows = urls_backup.fetch_in_system_municipalities(self.conn)

        self.assertEqual([row["safe_name"] for row in rows], ["gavle-2180"])
        self.assertEqual(
            urls_backup.build_backup(rows)["municipalities"]["gavle-2180"][
                "service_number"
            ],
            "1274",
        )


if __name__ == "__main__":
    unittest.main()
