"""The phone's auction house (android/game/phone_ah.py) and the parts of the setup script that feed it.

  python3 android/game/tests/test_phone_ah.py
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
import xifoserver  # noqa: E402

SIM = """import server_spells, sys
def buy_player_listings(*args): return 5
def main(): print(sys.argv[1:], buy_player_listings(1, 2, 3, 4, 5))
"""


class PhoneAuctionHouse(unittest.TestCase):
    def run_it(self, *args, sim=True):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "xifo_ah_sim.py").write_text((HERE.parent / "phone_ah.py").read_text("utf-8"), "utf-8")
            if sim:
                (tmp / "ah_sim.py").write_text(SIM)
                (tmp / "server_spells.py").write_text("")
            done = subprocess.run([sys.executable, "-I", str(tmp / "xifo_ah_sim.py"), *args], capture_output=True,
                                  text=True, cwd="/")
            return done.returncode, done.stdout.strip(), done.stderr

    def test_stock_only_never_buys(self):
        self.assertEqual(self.run_it("run", "--stock-only")[:2], (0, "['run'] 0"))
        self.assertEqual(self.run_it("run")[:2], (0, "['run'] 5"))

    def test_without_the_launchers_files(self):
        code, _out, err = self.run_it("run", sim=False)
        self.assertEqual(code, 1)
        self.assertIn("Update phone tools", err)

    def test_the_phone_gets_every_file_it_needs(self):
        script = xifoserver.phone_setup()
        files = next(line for line in script.splitlines() if line.startswith("KIT_FILES="))
        for name in ("/ah_sim.py", "/server_spells.py", "'/ah_*.json'"):
            self.assertIn(name, files)
        for name in ("ah_sim.py", "server_spells.py", "ah_prices.json"):
            self.assertTrue((KIT / name).is_file(), name)
        self.assertIn('/root/xifo-kit/ah_sim.py /root/xifo-kit/server_spells.py', script)
        self.assertIn('"server_dir":sys.argv[3]', script)
        self.assertIn("ah_sim.buy_player_listings = lambda", script)
        # the names the runner relies on are still the launcher's own
        sim = (KIT / "ah_sim.py").read_text("utf-8")
        for name in ("def buy_player_listings(", "bought = buy_player_listings(", "def main():"):
            self.assertEqual(sim.count(name), 1, name)


if __name__ == "__main__":
    unittest.main()
