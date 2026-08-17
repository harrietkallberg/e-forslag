"""Ops connect: sync staged kommuner before in_system flips (#51)."""

import unittest
from unittest.mock import MagicMock

from jobs.sync_proposals import municipalities_for_sync


class MunicipalitiesForSyncTests(unittest.TestCase):
    def test_force_sync_loads_a_staged_kommun_by_safe_name(self):
        staged = {"safe_name": "malmo-1280", "in_system": False}
        supabase = MagicMock()
        supabase.table.return_value.select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[staged]
        )

        rows = municipalities_for_sync(
            supabase,
            only_municipality="malmo-1280",
            force_in_system=True,
        )

        self.assertEqual(rows, [staged])

    def test_scheduled_sync_still_requires_in_system(self):
        supabase = MagicMock()
        supabase.table.return_value.select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"safe_name": "falun-2080", "in_system": True}]
        )

        rows = municipalities_for_sync(
            supabase,
            only_municipality=None,
            force_in_system=False,
        )

        self.assertEqual(len(rows), 1)
        supabase.table.return_value.select.return_value.eq.assert_called_with(
            "in_system", True
        )


if __name__ == "__main__":
    unittest.main()
