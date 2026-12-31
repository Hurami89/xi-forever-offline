"""An older Windows world's default text setting (launcher_setup.ensure_charset). Stand-in database client."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_setup as setup  # noqa: E402
import launcher_trove  # noqa: E402

CFG = {"mariadb_dir": "mariadb", "db_port": 3306, "db_user": "xi", "db_pass": "x", "db_name": "myworld"}


class WorldCharset(unittest.TestCase):
    def check(self, have, pending=None, code=0):
        ran, said = [], []

        def run(cmd, **_kw):
            ran.append(cmd[cmd.index("-e") + 1])
            return SimpleNamespace(returncode=code if "ALTER" in ran[-1] else 0, stdout=have, stderr="Lock wait timeout")
        with patch.object(launcher_trove, "restore_pending", return_value=pending):
            try:
                return setup.ensure_charset(CFG, log=said.append, run=run), ran, said
            except RuntimeError as problem:
                return problem, ran, said

    def test_latin1_world_gets_the_default_only(self):
        changed, ran, said = self.check("latin1\tlatin1_swedish_ci\n")
        self.assertIs(changed, True)
        self.assertEqual(ran[1], "SET SESSION lock_wait_timeout=15; ALTER DATABASE `myworld` CHARACTER SET utf8mb4 "
                                 "COLLATE utf8mb4_general_ci;")
        self.assertNotIn("TABLE", ran[1])
        self.assertEqual(len(said), 1)

    def test_a_utf8_world_is_left_alone(self):
        for have in ("utf8mb4\tutf8mb4_general_ci\n", "utf8mb3\tutf8mb3_general_ci\n", ""):
            changed, ran, said = self.check(have)
            self.assertIs(changed, False)
            self.assertEqual((len(ran), said), (1, []))

    def test_not_during_an_unfinished_restore(self):
        changed, ran, _said = self.check("latin1\tlatin1_swedish_ci\n", pending={"state": "importing"})
        self.assertIs(changed, False)
        self.assertEqual(ran, [])

    def test_a_refusal_is_raised_for_play_to_report(self):
        problem, _ran, said = self.check("latin1\tlatin1_swedish_ci\n", code=1)
        self.assertIsInstance(problem, RuntimeError)
        self.assertEqual(said, [])


if __name__ == "__main__":
    unittest.main()
