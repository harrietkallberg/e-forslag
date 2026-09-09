"""Migration filenames: unique numbers, ordered, and the real files parse.

The legacy Supabase series ended up with two files numbered 007 because nothing
checked. This is the check.
"""

import unittest
from pathlib import Path

from migration.apply_schema import (
    Migration,
    MigrationError,
    discover,
    parse_migration_filenames,
    pending,
)


class ParseMigrationFilenames(unittest.TestCase):
    def test_orders_by_number(self):
        parsed = parse_migration_filenames(
            ["0010_late.sql", "0002_middle.sql", "0001_first.sql"]
        )
        self.assertEqual(
            parsed,
            [("0001", "0001_first.sql"), ("0002", "0002_middle.sql"), ("0010", "0010_late.sql")],
        )

    def test_rejects_duplicate_numbers(self):
        with self.assertRaises(MigrationError) as ctx:
            parse_migration_filenames(
                ["0007_add_municipalities_base_url.sql", "0007_amne_sync_has_embedding.sql"]
            )
        self.assertIn("Duplicate migration number 0007", str(ctx.exception))

    def test_rejects_unnumbered_filename(self):
        with self.assertRaises(MigrationError):
            parse_migration_filenames(["initial_schema.sql"])

    def test_rejects_three_digit_number(self):
        with self.assertRaises(MigrationError):
            parse_migration_filenames(["001_create_tables.sql"])


class Pending(unittest.TestCase):
    FOUND = [
        Migration("0001", "0001_a.sql", Path("0001_a.sql")),
        Migration("0002", "0002_b.sql", Path("0002_b.sql")),
    ]

    def test_skips_applied_versions(self):
        self.assertEqual(pending(self.FOUND, ["0001"]), [self.FOUND[1]])

    def test_everything_pending_on_an_empty_database(self):
        self.assertEqual(pending(self.FOUND, []), self.FOUND)


class RealMigrationsDirectory(unittest.TestCase):
    def test_the_committed_migrations_parse(self):
        migrations = discover()
        self.assertGreaterEqual(len(migrations), 1)
        self.assertEqual(migrations[0].filename, "0001_initial_schema.sql")

    def test_numbers_are_unique(self):
        versions = [m.version for m in discover()]
        self.assertEqual(len(versions), len(set(versions)))


if __name__ == "__main__":
    unittest.main()
