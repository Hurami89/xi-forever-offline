"""Geomancer and Rune Fencer on the game's own job lists, while their switch is on.

(2026-12-29, FalconX51, Syfin: "none of the gear available in game has either of the SoA jobs listed on them. Even the
bell given at unlock is missing it") The game's item files say which jobs may wear each item, and the era set names no
Geomancer or Rune Fencer on anything but the pieces every job wears. Two things read those files and never ask the
server: the game's own equipment menu (your character could not put the gear on) and the Squads window's gear lists (a
mate's list showed only the every-job pieces). The server had the two jobs right all along.

While RULES > Optional jobs > "Geomancer and Rune Fencer" is on for the session, the two jobs are written into the job
list of every piece the server lets them wear at the level 75 cap (optional_item_jobs.json, made from the server's data
by dev/client/make_optional_item_jobs.py). With the switch off (and in an Era or Era+ session) they are taken out
again, so the item windows read as the era's.

Only the jobs field of a record is touched, and only a record that carries the expected item number. What was written
is remembered in the game folder (.forever-offline-optional-item-jobs.json), and only those are ever taken out: a
piece that named the job by itself (the every-job pieces, the two jobs' own gear from optional_jobs_gear.py) stays.

    python optional_item_jobs.py status | on | off [game folder]
"""
import json
import os
import struct
import sys
from pathlib import Path

from weapons.client_items import atomic, digest, writer_lock

KIT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KIT, "optional_item_jobs.json")
STATE = ".forever-offline-optional-item-jobs.json"
SIZE, ID_AT, JOBS_AT = 0x1400, 0x00, 0x18
BIT = {"GEO": 1 << 21, "RUN": 1 << 22}           # in the game's files a job's bit is its number (WAR 1 ... RUN 22)
OURS = BIT["GEO"] | BIT["RUN"]
# the item files with gear in them: (English, Japanese), and the first item number of each
TABLES = (("ROM/118/109.DAT", "ROM/0/7.DAT", 10240), ("ROM/118/108.DAT", "ROM/0/6.DAT", 16384),
          ("ROM/286/73.DAT", "ROM/286/72.DAT", 23040), ("ROM/217/21.DAT", "ROM/217/20.DAT", 28672))
DEC = bytes(((x >> 5) | (x << 3)) & 255 for x in range(256))
ENC = bytes(((x << 5) | (x >> 3)) & 255 for x in range(256))


def wanted():
    """{item: the bits the server allows}."""
    with open(DATA, encoding="utf-8") as handle:
        data = json.load(handle)
    out = {}
    for job, bit in BIT.items():
        for item in data[job]:
            out[item] = out.get(item, 0) | bit
    return out


def _state(root):
    path = root / STATE
    if not path.exists():
        return {}, None
    raw = path.read_bytes()
    saved = json.loads(raw)
    if not isinstance(saved, dict) or any(not isinstance(table, dict) or any(bits & ~OURS for bits in table.values())
                                         for table in saved.values()):
        raise ValueError("Unexpected optional item jobs record")
    return saved, raw


def _save(root, state, previous):
    """Writes the record; returns its bytes."""
    payload = json.dumps({rel: table for rel, table in state.items() if table}, sort_keys=True, separators=(",", ":")).encode("ascii")
    if previous is None and payload == b"{}":
        return None                                                # nothing of ours, and no record to keep
    if payload != previous:
        atomic(root / STATE, payload, digest(previous) if previous is not None else None)
    return payload


def _plan(path, first, want, mine):
    """What to write in one file: ({offset: (old jobs, new jobs)}, {item: bits that are ours afterwards})."""
    edits, after = {}, {}
    size = path.stat().st_size
    with path.open("rb") as stream:
        for item in sorted(set(want) | set(mine)):
            start = (item - first) * SIZE
            if start < 0 or start + SIZE > size:
                continue
            stream.seek(start)
            head = stream.read(JOBS_AT + 4).translate(DEC)
            if len(head) != JOBS_AT + 4 or struct.unpack_from("<I", head, ID_AT)[0] != item:
                continue                                           # not the record we know: it stays as it is
            jobs = struct.unpack_from("<I", head, JOBS_AT)[0]
            add = want.get(item, 0) & ~jobs                        # allowed by the server, not named by the game
            keep = mine.get(item, 0) & want.get(item, 0) & jobs    # written by us before and still wanted
            drop = mine.get(item, 0) & ~want.get(item, 0) & jobs   # written by us before and not wanted now
            new = (jobs | add) & ~drop
            if new != jobs:
                edits[start + JOBS_AT] = (jobs, new)
            if add | keep:
                after[item] = add | keep
    return edits, after


def follow(game, on, write=True):
    """Makes the game's item files follow the switch. Returns (job entries written, job entries taken out)."""
    root = Path(game)
    want = wanted() if on else {}
    added = removed = 0
    with writer_lock(root):
        state, previous = _state(root)
        for english, japanese, first in TABLES:
            for rel in (english, japanese):
                path = root / rel
                if not path.is_file() or path.stat().st_size % SIZE:
                    continue
                last = first + path.stat().st_size // SIZE
                mine = {int(item): bits for item, bits in state.get(rel, {}).items()}
                edits, after = _plan(path, first, {item: bits for item, bits in want.items() if first <= item < last}, mine)
                for old, new in edits.values():
                    added += bin(new & ~old).count("1")
                    removed += bin(old & ~new).count("1")
                if not write:
                    continue
                if edits:
                    # before the file: everything that may be ours, so a stop in between never leaves a job we wrote unowned
                    state[rel] = {str(item): mine.get(item, 0) | after.get(item, 0) for item in set(mine) | set(after)}
                    previous = _save(root, state, previous)
                    original = path.read_bytes()
                    data = bytearray(original)
                    for at, (old, new) in edits.items():
                        if data[at:at + 4].translate(DEC) != struct.pack("<I", old):
                            raise ValueError("An item's job list changed during setup")
                        data[at:at + 4] = struct.pack("<I", new).translate(ENC)
                    atomic(path, bytes(data), digest(original))
                state[rel] = {str(item): bits for item, bits in after.items()}
                previous = _save(root, state, previous)
    return added, removed


def apply(game, on, log=print):
    """The launcher's step. Returns a line for the log, or None when there was nothing to do."""
    if not game or not os.path.isdir(game) or not os.path.isfile(DATA):
        return None
    added, removed = follow(game, bool(on))
    if added:
        return "Optional jobs: Geomancer and Rune Fencer are on the gear they can wear (%d job entries in the game's item files)." % added
    if removed:
        return "Optional jobs: Geomancer and Rune Fencer are off, the game's item files name the era's jobs again (%d job entries)." % removed
    return None


def status(game):
    root = Path(game)
    want = wanted()
    out = []
    for english, japanese, first in TABLES:
        for rel in (english, japanese):
            path = root / rel
            if not path.is_file() or path.stat().st_size % SIZE:
                out.append("%s: not there" % rel)
                continue
            last = first + path.stat().st_size // SIZE
            mine = {item: bits for item, bits in want.items() if first <= item < last}
            edits, _after = _plan(path, first, mine, {})
            out.append("%s: %d of %d pieces name every job the server allows" % (rel, len(mine) - len(edits), len(mine)))
    return out


def main(argv):
    action = argv[1] if len(argv) > 1 else "status"
    if len(argv) > 2:
        game = argv[2]
    else:
        with open(os.path.join(KIT, "config.json"), encoding="utf-8-sig") as handle:
            game = json.load(handle).get("ffxi_client_dir", "")
    if action in ("on", "off"):
        print(apply(game, action == "on") or "Optional jobs: the game's item files are as they should be.")
    elif action == "status":
        print("\n".join(status(game)))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
