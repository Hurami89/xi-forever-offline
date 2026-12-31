"""Makes optional_item_jobs.json: every piece of gear the server lets a Geomancer or a Rune Fencer wear at the level 75
cap, for optional_item_jobs.py (which writes the two jobs into the game's own item files while their switch is on).

    python dev/client/make_optional_item_jobs.py <server folder>

Read from the server: sql/item_equipment.sql, then the job lists modules/phoenix/sql/pxi_item_equipment.sql sets (its
shields lose jobs). Gear above level 75 or with an item level is left out, and so are the pieces optional_jobs_gear.py
writes itself (the two jobs' own armour and weapons, which have their levels changed there).
"""
import json
import os
import re
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEO, RUN = 1 << 20, 1 << 21                       # the server's bit is the job's number less one


def read(server):
    rows = {}
    with open(os.path.join(server, "sql", "item_equipment.sql"), encoding="utf-8", errors="replace") as handle:
        for line in handle:
            found = re.match(r"INSERT INTO `item_equipment` VALUES \((\d+),'[^']*',(\d+),(\d+),(\d+),", line)
            if found:
                item, level, ilevel, jobs = map(int, found.groups())
                rows[item] = [level, ilevel, jobs]
    phoenix = os.path.join(server, "modules", "phoenix", "sql", "pxi_item_equipment.sql")
    if os.path.isfile(phoenix):
        with open(phoenix, encoding="utf-8-sig") as handle:
            text = re.sub(r"/\*.*?\*/", "", handle.read(), flags=re.S)
        for jobs, item in re.findall(r"^\s*UPDATE `item_equipment` SET `jobs` = (\d+) WHERE `itemId` = (\d+);", text, re.M):
            if int(item) in rows:
                rows[int(item)][2] = int(jobs)
    return rows


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    rows = read(argv[1])
    with open(os.path.join(KIT, "optional_jobs_gear.json"), encoding="utf-8") as handle:
        own = json.load(handle)
    skip = {entry["id"] for entry in own["armour"] + own["weapons"]}
    out = {"GEO": [], "RUN": []}
    for item in sorted(rows):
        level, ilevel, jobs = rows[item]
        if level > 75 or ilevel or item in skip:
            continue
        if jobs & GEO:
            out["GEO"].append(item)
        if jobs & RUN:
            out["RUN"].append(item)
    path = os.path.join(KIT, "optional_item_jobs.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write('{\n"GEO": %s,\n"RUN": %s\n}\n' % tuple(json.dumps(out[job], separators=(",", ":")) for job in ("GEO", "RUN")))
    print("optional_item_jobs.json: %d for Geomancer, %d for Rune Fencer" % (len(out["GEO"]), len(out["RUN"])))


if __name__ == "__main__":
    main(sys.argv)
