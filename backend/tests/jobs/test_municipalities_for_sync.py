"""Ops connect: sync staged kommuner before in_system flips (#51)."""

import unittest

from jobs.sync_proposals import municipalities_for_sync


class FakeCursor:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self._conn.statements.append((" ".join(sql.split()), params))

    def fetchall(self):
        return self._conn.rows


class FakeConn:
    def __init__(self, rows):
        self.rows = rows
        self.statements = []

    def cursor(self):
        return FakeCursor(self)


class MunicipalitiesForSyncTests(unittest.TestCase):
    def test_force_sync_loads_a_staged_kommun_by_safe_name(self):
        staged = {"safe_name": "malmo-1280", "in_system": False}
        conn = FakeConn([staged])

        rows = municipalities_for_sync(
            conn,
            only_municipality="malmo-1280",
            force_in_system=True,
        )

        self.assertEqual(rows, [staged])
        sql, params = conn.statements[0]
        self.assertNotIn("in_system", sql)
        self.assertEqual(params, ("malmo-1280",))

    def test_scheduled_sync_still_requires_in_system(self):
        conn = FakeConn([{"safe_name": "falun-2080", "in_system": True}])

        rows = municipalities_for_sync(
            conn,
            only_municipality=None,
            force_in_system=False,
        )

        self.assertEqual(len(rows), 1)
        sql, _params = conn.statements[0]
        self.assertIn("WHERE in_system", sql)

    def test_scheduled_sync_filters_a_named_kommun_out_of_the_in_system_set(self):
        conn = FakeConn(
            [
                {"safe_name": "falun-2080", "in_system": True},
                {"safe_name": "gavle-2180", "in_system": True},
            ]
        )

        rows = municipalities_for_sync(
            conn,
            only_municipality="gavle-2180",
            force_in_system=False,
        )

        self.assertEqual([row["safe_name"] for row in rows], ["gavle-2180"])


if __name__ == "__main__":
    unittest.main()
