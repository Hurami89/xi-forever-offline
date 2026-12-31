#!/usr/bin/env python3
"""(XIFO Hub) The phone's auction house: the PC launcher's own ah_sim.py, from the launcher files of the version this
phone runs. ah_config (the phone tools' common.sh) puts them beside this file each time the stocking starts.

  xifo_ah_sim.py run [--stock-only]      --stock-only: items are listed, and a player's listings are never bought
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)          # (python -I leaves the script's own folder out)

if not os.path.isfile(os.path.join(HERE, "ah_sim.py")):
    sys.exit("The auction house needs the launcher's files. Tap Update phone tools with the internet on, then start the server.")
import ah_sim  # noqa: E402

if "--stock-only" in sys.argv:
    sys.argv.remove("--stock-only")
    ah_sim.buy_player_listings = lambda *_args, **_kw: 0
ah_sim.main()
