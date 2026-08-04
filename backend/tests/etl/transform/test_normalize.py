"""Aggregation seam: Röstlänk for the standard show/matter URL (#20)."""

import unittest

from etl.transform.normalize import attach_rostlank


class AttachRostlankTests(unittest.TestCase):
    def test_forms_standard_show_url_from_base_and_matter_id(self):
        self.assertEqual(
            attach_rostlank(
                {
                    "matter_id": "1234",
                    "base_url": "https://sjalvservice.gavle.se/forslag/",
                }
            ),
            "https://sjalvservice.gavle.se/forslag/show/1234",
        )

    def test_returns_null_when_base_or_matter_id_missing(self):
        self.assertIsNone(attach_rostlank({"matter_id": "1234"}))
        self.assertIsNone(attach_rostlank({"base_url": "https://sjalvservice.gavle.se/forslag/"}))
        self.assertIsNone(attach_rostlank({}))
        self.assertIsNone(
            attach_rostlank(
                {
                    "matter_id": "",
                    "base_url": "https://sjalvservice.gavle.se/forslag/",
                }
            )
        )


if __name__ == "__main__":
    unittest.main()