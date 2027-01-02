"""Reconcile a fresh character card after an app delivery receipt was lost."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KIT, "dev", "craftzilla"))
import test_craftzilla_sync as Z

A, L, OWNER = Z.A, Z.L, Z.OWNER


class CraftSnapshot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.hub = A.Armory(self.folder)
        self.card = Z.card(crafts={"Cooking": {"rank": 6, "skill": 60}})
        self.hub.sync(OWNER, {"cards": [self.card, Z.card(name="Other")]})
        self.batch = {"char": "Hurami", "id": "craft-1234", "craft": {"skills": {"Cooking": 100}, "n": 100, "earned": 650}}
        self.assertTrue(self.hub.fish(OWNER, self.batch)["ok"])

    def test_character_sync_reconciles_applied_report_after_failed_receipt(self):
        db = Z.world()
        self.addCleanup(db.close)
        db.execute("INSERT INTO char_skills VALUES (1, 56, 600, 6)")
        db.commit()
        settings = {"key": "a" * 48, "applied": [], "links": {}, "sync": False, "visibility": {}}

        class Connection:
            def __getattr__(self, name):
                return getattr(db, name)

            def close(self):
                pass

        def request(data, path, body=None):
            if path == "/armory/api/fish":
                return self.hub.reports(OWNER)
            if path == "/armory/api/fish/done":
                return {"error": "the armory answered 502"}
            self.assertEqual(path, "/armory/api/sync")
            return self.hub.sync(OWNER, body)

        with patch.object(L, "connect", return_value=Connection()), patch.object(L, "call", request), \
                patch.object(L, "load", side_effect=lambda kit: dict(settings)), \
                patch.object(L, "save", side_effect=lambda data, kit: settings.update(data)), \
                patch.object(L, "_has", return_value=False), patch.object(L, "_trove_on", return_value=False), \
                patch.object(L, "fishing_rates", return_value={}), patch.object(L, "craft_world", return_value=None):
            self.assertEqual(L.fish({}, self.folder, lambda line: None), 1)
            self.assertEqual(self.hub.me(OWNER)["pending"][0]["id"], self.batch["id"])
            self.assertTrue(self.hub.fish(OWNER, dict(self.batch, id="new-work"))["ok"])
            self.assertEqual(L.sync({}, self.folder, lambda line: None, names=["Hurami"], for_phone=True)["Hurami"], "ok")
        snap = self.hub.me(OWNER)
        card = next(c for c in snap["cards"] if c["name"] == "Hurami")
        self.assertEqual((card["crafts"]["Cooking"]["skill"], card["gil"]), (70, 5650))
        self.assertEqual([r["id"] for r in snap["pending"]], ["new-work"])
        self.assertTrue(self.hub.fish(OWNER, self.batch)["again"])
        self.assertNotIn("applied", card)

    def test_unrelated_or_rejected_cards_do_not_clear_any_receipts(self):
        for cards in ([], [Z.card(name="Other")], [{"name": "Hurami", "crafts": {"Cooking": {"skill": "invalid"}}}]):
            self.hub.sync(OWNER, {"cards": cards, "applied": [self.batch["id"]]})
            self.assertEqual(len(self.hub.reports(OWNER)["reports"]), 1)
        self.hub.sync("other", {"cards": [self.card], "applied": [self.batch["id"]]})
        self.hub.sync(OWNER, {"cards": [self.card]})
        self.assertEqual(len(self.hub.reports(OWNER)["reports"]), 1)

    def test_restore_does_not_forward_another_launchers_receipts(self):
        first, second = "a" * 48, "b" * 48
        rid = self.batch["id"]
        backup = os.path.join(self.folder, "mock.sql")
        with patch.object(L, "_real_install", return_value=False):
            L.save({"key": first, "applied": [rid], "pending_receipts": {rid: "Hurami"}}, self.folder)
            with open(backup + L.KEY_EXT, "w", encoding="utf-8") as handle:
                handle.write(second)
            self.assertEqual(L.adopt_key_beside(backup, self.folder), "adopted")
            self.assertNotIn(rid, L.load(self.folder)["applied"])

            def request(data, path, body=None):
                self.assertEqual(data["key"], second)
                self.assertNotIn("applied", body)
                return self.hub.sync(OWNER, body)

            with patch.object(L, "connect", return_value=Z.world()), patch.object(L, "call", request), \
                    patch.object(L, "_has", return_value=False), patch.object(L, "_trove_on", return_value=False), \
                    patch.object(L, "fishing_rates", return_value={}), patch.object(L, "craft_world", return_value=None):
                L.sync({}, self.folder, lambda line: None, names=["Hurami"], for_phone=True)
            self.assertEqual(len(self.hub.reports(OWNER)["reports"]), 1)
            with open(backup + L.KEY_EXT, "w", encoding="utf-8") as handle:
                handle.write(first)
            self.assertEqual(L.adopt_key_beside(backup, self.folder), "adopted")
            self.assertEqual(L.load(self.folder)["applied"], [rid])
            self.assertEqual(L.load(self.folder)["pending_receipts"], {rid: "Hurami"})

    def test_profile_switch_during_import_keeps_original_replay_guard(self):
        first, second = "a" * 48, "b" * 48
        settings = {"key": first, "applied": []}

        def switched(*args):
            settings["key"] = second
            return [self.batch["id"]]

        with patch.object(L, "load", side_effect=lambda kit: dict(settings)), \
                patch.object(L, "save", side_effect=lambda data, kit: settings.update(data)), \
                patch.object(L, "call", return_value=self.hub.reports(OWNER)) as api, \
                patch.object(L, "connect", return_value=Z.world()), patch.object(L, "apply_reports", switched), \
                patch.object(L, "_trove_on", return_value=False):
            self.assertEqual(L.fish({}, self.folder, lambda line: None), 1)
            self.assertEqual(api.call_count, 1)
        self.assertEqual(settings["applied"], [])
        self.assertEqual(L._receipt_history(settings, first)["applied"], [self.batch["id"]])


if __name__ == "__main__":
    unittest.main()
