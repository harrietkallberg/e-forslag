"""Moving the 129 mirrored attachments onto Neon Object Storage (ADR 0007)."""

import unittest

from migration.supabase_storage_to_neon import copy_object, repoint_files, storage_paths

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


def neon_url(key):
    return f"https://branch.storage.neon.tech/proposal-files/{key}"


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


class FakeResponse:
    def __init__(self, content=b"png", content_type="image/png"):
        self.content = content
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.requested = []

    def get(self, url, timeout=None):
        self.requested.append(url)
        if self.error:
            raise self.error
        return self.response


class FakeStore:
    def __init__(self, present=(), upload_error=None):
        self.objects = {}
        self.present = set(present)
        self.upload_error = upload_error
        self.content_types = {}

    def exists(self, key):
        return key in self.present or key in self.objects

    def upload(self, key, body, *, content_type):
        if self.upload_error:
            raise self.upload_error
        self.objects[key] = body
        self.content_types[key] = content_type

    def public_url(self, key):
        return neon_url(key)


class CopyObjectTests(unittest.TestCase):
    def test_copies_the_bytes_and_keeps_the_content_type(self):
        session, store = FakeSession(), FakeStore()

        self.assertEqual(copy_object(session, store, MIRRORED), "copied")

        self.assertEqual(session.requested, [SUPABASE_URL])
        self.assertEqual(store.objects[KEY], b"png")
        self.assertEqual(store.content_types[KEY], "image/png")

    def test_an_object_already_in_the_bucket_is_not_fetched_again(self):
        session, store = FakeSession(), FakeStore(present=[KEY])

        self.assertEqual(copy_object(session, store, MIRRORED), "present")
        self.assertEqual(session.requested, [])

    def test_a_download_failure_is_reported_not_raised(self):
        session = FakeSession(error=ConnectionError("gone"))
        logged = []

        self.assertEqual(
            copy_object(session, FakeStore(), MIRRORED, log=logged.append), "failed"
        )
        self.assertIn(KEY, logged[0])

    def test_an_upload_failure_is_reported_not_raised(self):
        store = FakeStore(upload_error=RuntimeError("bucket missing"))
        logged = []

        self.assertEqual(
            copy_object(FakeSession(), store, MIRRORED, log=logged.append), "failed"
        )
        self.assertIn("bucket missing", logged[0])

    def test_an_entry_with_no_storage_url_cannot_be_copied(self):
        entry = {"storage_path": KEY, "name": "Kartbild.png"}
        logged = []

        self.assertEqual(
            copy_object(FakeSession(), FakeStore(), entry, log=logged.append), "failed"
        )


if __name__ == "__main__":
    unittest.main()
