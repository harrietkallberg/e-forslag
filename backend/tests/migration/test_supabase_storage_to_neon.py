"""Moving the 129 mirrored attachments onto Neon Object Storage (ADR 0007)."""

import unittest

from fakes import FakeObjectStore, FakeSession

from migration.supabase_storage_to_neon import (
    Outcome,
    copy_object,
    repoint_files,
    storage_paths,
)

SUPABASE_URL = (
    "https://project.supabase.co/storage/v1/object/public/proposal_files/"
    "mark-1463/36616/0-Kartbild.png"
)
KEY = "mark-1463/36616/0-Kartbild.png"

MIRRORED = {
    "name": "Kartbild.png",
    "source_url": "https://mark.se/file/1",
    "storage_path": KEY,
    "storage_url": SUPABASE_URL,
}
PROVENANCE_ONLY = {"name": "Bilaga.pdf", "source_url": "https://mark.se/file/2"}


NEON_BASE = "https://branch.storage.neon.tech/proposal-files"


def neon_url(key):
    return f"{NEON_BASE}/{key}"


def fake_store(**kwargs):
    return FakeObjectStore(base=NEON_BASE, **kwargs)


class StoragePathsTests(unittest.TestCase):
    def test_only_entries_that_were_actually_mirrored_count(self):
        """2,243 file entries exist; the 129 with a storage_path are the mirrors."""
        self.assertEqual(storage_paths([MIRRORED, PROVENANCE_ONLY]), [KEY])

    def test_no_files_is_not_an_error(self):
        self.assertEqual(storage_paths([]), [])
        self.assertEqual(storage_paths(None), [])


class RepointFilesTests(unittest.TestCase):
    def test_rewrites_the_url_and_keeps_the_key(self):
        out = repoint_files([MIRRORED], neon_url)
        self.assertEqual(out[0]["storage_url"], neon_url(KEY))
        self.assertEqual(out[0]["storage_path"], KEY)
        self.assertEqual(out[0]["name"], "Kartbild.png")
        self.assertEqual(out[0]["source_url"], "https://mark.se/file/1")

    def test_leaves_provenance_only_entries_alone(self):
        out = repoint_files([MIRRORED, PROVENANCE_ONLY], neon_url)
        self.assertEqual(out[1], PROVENANCE_ONLY)

    def test_an_already_repointed_row_needs_no_update(self):
        repointed = repoint_files([MIRRORED], neon_url)
        self.assertIsNone(repoint_files(repointed, neon_url))

    def test_a_row_with_nothing_mirrored_needs_no_update(self):
        self.assertIsNone(repoint_files([PROVENANCE_ONLY], neon_url))

    def test_the_input_is_not_mutated(self):
        entry = dict(MIRRORED)
        repoint_files([entry], neon_url)
        self.assertEqual(entry["storage_url"], SUPABASE_URL)

    def test_an_object_that_failed_to_copy_keeps_its_supabase_url(self):
        """That link still works and is the only record of where the bytes are."""
        self.assertIsNone(repoint_files([MIRRORED], neon_url, moved=set()))

    def test_only_the_keys_that_moved_are_repointed(self):
        other = {**MIRRORED, "storage_path": "other/1/0-a.pdf"}
        out = repoint_files([MIRRORED, other], neon_url, moved={KEY})
        self.assertEqual(out[0]["storage_url"], neon_url(KEY))
        self.assertEqual(out[1]["storage_url"], SUPABASE_URL)


class CopyObjectTests(unittest.TestCase):
    def test_copies_the_bytes_and_keeps_the_content_type(self):
        session, store = FakeSession(), fake_store()

        self.assertEqual(copy_object(session, store, MIRRORED), Outcome.COPIED)

        self.assertEqual(session.requested, [SUPABASE_URL])
        self.assertEqual(store.objects[KEY], b"png-bytes")
        self.assertEqual(store.content_types[KEY], "image/png")

    def test_an_object_already_in_the_bucket_is_not_fetched_again(self):
        session, store = FakeSession(), fake_store(present=[KEY])

        self.assertEqual(copy_object(session, store, MIRRORED), Outcome.PRESENT)
        self.assertEqual(session.requested, [])

    def test_a_download_failure_is_reported_not_raised(self):
        session = FakeSession(error=ConnectionError("gone"))
        logged = []

        self.assertEqual(
            copy_object(session, fake_store(), MIRRORED, log=logged.append), Outcome.FAILED
        )
        self.assertIn(KEY, logged[0])

    def test_an_upload_failure_is_reported_not_raised(self):
        store = fake_store(upload_error=RuntimeError("bucket missing"))
        logged = []

        self.assertEqual(
            copy_object(FakeSession(), store, MIRRORED, log=logged.append), Outcome.FAILED
        )
        self.assertIn("bucket missing", logged[0])

    def test_an_entry_with_no_storage_url_cannot_be_copied(self):
        entry = {"storage_path": KEY, "name": "Kartbild.png"}
        logged = []

        self.assertEqual(
            copy_object(FakeSession(), fake_store(), entry, log=logged.append), Outcome.FAILED
        )


if __name__ == "__main__":
    unittest.main()
