"""Bifogade filer: mirror only Aktivt (Röstning pågår) Förslag."""

import unittest

from fakes import FakeObjectStore, FakeResponse

from etl.load.proposals_store import MemoryProposalsStore
from etl.transform.proposal_files import (
    apply_proposal_files,
    drop_mirrored_files_outside_keep_set,
    keeps_mirrored_files,
)


class KeepsMirroredFilesTests(unittest.TestCase):
    def test_keeps_when_in_active_feed_and_rostning_pagar(self):
        self.assertTrue(
            keeps_mirrored_files(
                in_active_feed=True,
                standardized_decision="Röstning pågår",
            )
        )

    def test_drops_when_not_in_active_feed(self):
        self.assertFalse(
            keeps_mirrored_files(
                in_active_feed=False,
                standardized_decision="Röstning pågår",
            )
        )

    def test_drops_when_status_is_not_rostning_pagar(self):
        self.assertFalse(
            keeps_mirrored_files(
                in_active_feed=True,
                standardized_decision="Utredning pågår",
            )
        )


class ApplyProposalFilesTests(unittest.TestCase):
    def test_mirrors_when_aktivt(self):
        storage = bucket = FakeObjectStore()
        files = [{"name": "skiss.png", "url": "https://kommun.example/file/1"}]

        out = apply_proposal_files(
            storage,
            "gavle",
            "488861",
            files,
            in_active_feed=True,
            standardized_decision="Röstning pågår",
            http_get=lambda url, timeout=None: FakeResponse(),
        )

        self.assertEqual(
            out,
            [
                {
                    "name": "skiss.png",
                    "source_url": "https://kommun.example/file/1",
                    "storage_path": "gavle/488861/0-skiss.png",
                    "storage_url": "https://storage.example/gavle/488861/0-skiss.png",
                }
            ],
        )
        self.assertEqual(bucket.objects["gavle/488861/0-skiss.png"], b"png-bytes")

    def test_does_not_download_when_avslutat(self):
        storage = bucket = FakeObjectStore()
        fetched = []

        def http_get(url, timeout=None):
            fetched.append(url)
            return FakeResponse()

        out = apply_proposal_files(
            storage,
            "gavle",
            "488861",
            [{"name": "skiss.png", "url": "https://kommun.example/file/1"}],
            in_active_feed=False,
            standardized_decision="Utredning pågår",
            http_get=http_get,
        )

        self.assertEqual(
            out,
            [{"name": "skiss.png", "source_url": "https://kommun.example/file/1"}],
        )
        self.assertEqual(fetched, [])
        self.assertEqual(bucket.objects, {})

    def test_removes_storage_objects_when_leaving_aktivt(self):
        storage = bucket = FakeObjectStore()
        path = "gavle/488861/0-skiss.png"
        bucket.objects[path] = b"png-bytes"
        files = [
            {
                "name": "skiss.png",
                "source_url": "https://kommun.example/file/1",
                "storage_path": path,
                "storage_url": f"https://storage.example/{path}",
            }
        ]

        out = apply_proposal_files(
            storage,
            "gavle",
            "488861",
            files,
            in_active_feed=False,
            standardized_decision="Utredning pågår",
        )

        self.assertEqual(
            out,
            [{"name": "skiss.png", "source_url": "https://kommun.example/file/1"}],
        )
        self.assertEqual(bucket.removed, [path])
        self.assertNotIn(path, bucket.objects)

    def test_remirrors_from_source_url_when_becoming_aktivt_again(self):
        storage = bucket = FakeObjectStore()
        files = [
            {
                "name": "skiss.png",
                "source_url": "https://kommun.example/file/1",
            }
        ]

        out = apply_proposal_files(
            storage,
            "gavle",
            "488861",
            files,
            in_active_feed=True,
            standardized_decision="Röstning pågår",
            http_get=lambda url, timeout=None: FakeResponse(),
        )

        self.assertEqual(out[0]["storage_path"], "gavle/488861/0-skiss.png")
        self.assertEqual(out[0]["source_url"], "https://kommun.example/file/1")
        self.assertEqual(bucket.objects["gavle/488861/0-skiss.png"], b"png-bytes")

    def test_removes_bucket_objects_by_matter_prefix_when_json_has_no_storage_path(self):
        storage = bucket = FakeObjectStore()
        path = "gavle/488861/0-skiss.png"
        bucket.objects[path] = b"png-bytes"

        out = apply_proposal_files(
            storage,
            "gavle",
            "488861",
            [{"name": "skiss.png", "url": "https://kommun.example/file/1"}],
            in_active_feed=False,
            standardized_decision="Utredning pågår",
        )

        self.assertEqual(
            out,
            [{"name": "skiss.png", "source_url": "https://kommun.example/file/1"}],
        )
        self.assertEqual(bucket.removed, [path])
        self.assertNotIn(path, bucket.objects)


class DropMirroredFilesOutsideKeepSetTests(unittest.TestCase):
    def test_strips_storage_for_row_no_longer_in_active_set(self):
        path = "gavle/100/0-skiss.png"
        storage = bucket = FakeObjectStore()
        bucket.objects[path] = b"png-bytes"
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "gavle",
                    "matter_id": "100",
                    "voting_active": False,
                    "raw_decision": "Beslutad",
                    "files": [
                        {
                            "name": "skiss.png",
                            "source_url": "https://kommun.example/file/1",
                            "storage_path": path,
                            "storage_url": f"https://storage.example/{path}",
                        }
                    ],
                },
                {
                    "municipality_safe_name": "gavle",
                    "matter_id": "200",
                    "voting_active": True,
                    "files": [
                        {
                            "name": "other.png",
                            "source_url": "https://kommun.example/file/2",
                            "storage_path": "gavle/200/0-other.png",
                            "storage_url": "https://storage.example/gavle/200/0-other.png",
                        }
                    ],
                },
            ],
            decision_mappings=[
                {
                    "municipality_safe_name": "gavle",
                    "raw_decision": "Beslutad",
                    "standardized_decision": "Utredning pågår",
                }
            ],
        )

        drop_mirrored_files_outside_keep_set(
            storage,
            store,
            "gavle",
            active_matter_ids={"200"},
        )

        left = store.get("gavle", "100")
        still = store.get("gavle", "200")
        self.assertEqual(
            left["files"],
            [{"name": "skiss.png", "source_url": "https://kommun.example/file/1"}],
        )
        self.assertEqual(still["files"][0]["storage_path"], "gavle/200/0-other.png")
        self.assertEqual(bucket.removed, [path])

    def test_deletes_orphaned_objects_after_files_json_already_lost_storage_path(self):
        path = "gavle/100/0-skiss.png"
        storage = bucket = FakeObjectStore()
        bucket.objects[path] = b"png-bytes"
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "gavle",
                    "matter_id": "100",
                    "voting_active": False,
                    "raw_decision": "Beslutad",
                    "files": [
                        {
                            "name": "skiss.png",
                            "source_url": "https://kommun.example/file/1",
                        }
                    ],
                }
            ],
            decision_mappings=[
                {
                    "municipality_safe_name": "gavle",
                    "raw_decision": "Beslutad",
                    "standardized_decision": "Utredning pågår",
                }
            ],
        )

        drop_mirrored_files_outside_keep_set(
            storage,
            store,
            "gavle",
            active_matter_ids=set(),
        )

        self.assertEqual(bucket.removed, [path])
        self.assertNotIn(path, bucket.objects)


if __name__ == "__main__":
    unittest.main()
