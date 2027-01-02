"""Exercise the app's actual report queue and launcher with synthetic data, offline."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KIT, "dev", "craftzilla"))
import test_craftzilla_sync as fixture

A, L, OWNER = fixture.A, fixture.L, fixture.OWNER


class FishingQueue(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = work.name
        self.arm = A.Armory(work.name)
        self.arm.sync(OWNER, {"cards": [fixture.card()]})
        self.report = {"char": "Hurami", "id": "fish-00001", "catches": [{"item": 4401, "count": 1600}]}

    def test_large_catch_and_sale_credit_apply_once_across_lost_confirmation(self):
        self.assertTrue(self.arm.fish(OWNER, self.report)["ok"])
        self.assertTrue(self.arm.fish(OWNER, self.report)["again"])
        self.assertEqual(self.arm.me(OWNER)["pending"][0]["count"], 1600)
        self.assertTrue(self.arm.fish(OWNER, {"id": "sale-0001", "char": "Hurami", "craft": {"earned": 650}})["ok"])
        conn = fixture.world()
        self.addCleanup(conn.close)
        logs, attempts = [], []

        class World:
            def __getattr__(self, key):
                return getattr(conn, key)

            def close(self):
                pass

        def request(data, path, body=None):
            if path == "/armory/api/fish":
                return self.arm.reports(OWNER)
            self.assertEqual(path, "/armory/api/fish/done")
            attempts.append(body["ids"])
            if len(attempts) == 1:
                return {"error": "the armory answered 502"}
            return self.arm.reports_done(OWNER, body["ids"])

        with patch.object(L, "call", request), patch.object(L, "connect", return_value=World()) as connect, \
                patch.object(L, "_has", return_value=False), patch.object(L, "_trove_on", return_value=False), \
                patch.object(L, "_real_install", return_value=False):
            self.assertEqual(L.fish({}, self.folder, logs.append), 2)
            self.assertTrue(any("502" in line and "PLAY" in line for line in logs), logs)
            self.assertEqual(len(self.arm.me(OWNER)["pending"]), 2)
            self.assertEqual(L.fish({}, self.folder, logs.append), 0)
            self.assertEqual(connect.call_count, 1)
        self.assertEqual(attempts[0], attempts[1])
        self.assertEqual(self.arm.me(OWNER)["pending"], [])
        self.assertEqual(conn.execute("SELECT SUM(quantity) FROM delivery_box WHERE itemid = 4401").fetchone()[0], 1600)
        self.assertEqual(conn.execute("SELECT quantity FROM char_inventory WHERE itemId = 65535").fetchone()[0], 5650)
        self.assertTrue(self.arm.fish(OWNER, self.report)["again"])

    def test_limit_is_number_of_reports_not_number_of_fish(self):
        with patch.object(self.arm, "save"):
            for n in range(A.MAX_REPORTS):
                self.assertTrue(self.arm.fish(OWNER, dict(self.report, id=f"fish-{n:05d}"))["ok"])
            self.assertIn("PLAY", self.arm.fish(OWNER, dict(self.report, id="fish-full"))["error"])
            self.assertTrue(self.arm.fish(OWNER, self.report)["again"])
            self.arm.reports_done(OWNER, [self.report["id"]])
            self.assertTrue(self.arm.fish(OWNER, dict(self.report, id="fish-full"))["ok"])

    def test_oversize_does_not_acknowledge_or_enqueue_partial_report(self):
        for rows in ([{"item": 4401, "count": A.MAX_CATCH * 999 + 1}], [{"item": 4401, "count": 1}] * (A.MAX_CATCH + 1)):
            self.assertIn("error", self.arm.fish(OWNER, dict(self.report, catches=rows)))
            self.assertEqual(self.arm.reports(OWNER)["reports"], [])

    def test_legacy_wire_format_preserves_counts_and_bait(self):
        report = dict(self.report, catches=[{"item": 4401, "count": n} for n in (999, 601)],
                      bait=[{"item": 17396, "count": 10451}])
        self.assertTrue(self.arm.fish(OWNER, report)["ok"])
        saved = self.arm.reports(OWNER)["reports"][0]
        self.assertEqual(sum(c["count"] for c in saved["catches"]), 1600)
        self.assertEqual(sum(c["count"] for c in saved["bait"]), 10451)


if __name__ == "__main__":
    unittest.main()
