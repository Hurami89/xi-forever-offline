"""The four optional jobs in the game's own merit menu, while their switch is on.

(2026-12-31, Junsei Koikaze, Albe: "Scrolling thru merits window for the player, the 4 post TOAU jobs (RUN, GEO, SCH,
DNC) are not displayed") The merit menu takes its lines from one of the game's text files (ROM/169/75.DAT). The era set
of that file has placeholders ("MeripoName24") where Dancer, Scholar, Geomancer and Rune Fencer stand, and nothing where
their group 2 merits stand, so the menu shows none of it. The server takes the merits all along (!merits up works).

While RULES > Optional jobs has a pair of jobs on for the session, their lines are written back into the game's file:
the two job names with their help text, and the name and help text of each of their merits. The merit lines are copied
from the player's own original of the file (<kit>/dat-backup, kept there when the era files were installed), so no game
text is shipped with the kit; the job's help text is written here, with this world's group limits. With the switch off
(and in an Era or Era+ session) the era's lines are put back.

Only those lines are touched. What stood there before is remembered in the game folder
(.forever-offline-optional-merit-menu.json), and a line is put back only while it still is the one written here.

    python optional_merit_menu.py status | on | off [game folder]
"""
import json
import os
import struct
import sys
from pathlib import Path

from weapons.client_items import atomic, digest, writer_lock

KIT = os.path.dirname(os.path.abspath(__file__))
REL = "ROM/169/75.DAT"
STATE = ".forever-offline-optional-merit-menu.json"
MAGIC, HEAD, COUNT = b"d_msg\0\0\0", 0x40, 4098
ENTRY_HEAD = struct.pack("<10I", 1, 12, 0, 1, 0, 0, 0, 0, 0, 0)     # one text field, as every line of this file has
# a line's number is the merit's own (data/merits.yaml id: the name, and the help text one above it); a category's is
# twice its number (Dancer 24, Scholar 25, Geomancer 27, Rune Fencer 28)
LINES = {
    "main.ENABLE_SCH_DNC": ((48, 52), (0x0600, 0x0608), (0x0640, 0x0648), (0x0C80, 0x0C88), (0x0CC0, 0x0CCC)),
    "main.ENABLE_GEO_RUN": ((54, 58), (0x06C0, 0x06CA), (0x0700, 0x070A), (0x0D40, 0x0D48), (0x0D80, 0x0D88)),
}
# the era file's wording for a job, with this world's limits (the server's merits.yaml: 10 in group 1, 6 in group 2)
JOBS = {49: "dancer", 51: "scholar", 55: "geomancer", 57: "rune fencer"}
HELP = "Adjust various %s abilities.\nGroup 1 max. total ability increases: 10\nGroup 2 max. total ability increases: 6"
INV = bytes(x ^ 0xFF for x in range(256))


def entry(text):
    raw = text.encode("ascii")
    return ENTRY_HEAD + raw + b"\0" * (4 - len(raw) % 4)


def text_of(line):
    """A line's text, or None when it is not the plain one-field line this file is made of."""
    if len(line) < len(ENTRY_HEAD) + 4 or line[:len(ENTRY_HEAD)] != ENTRY_HEAD or len(line) % 4:
        return None
    body = line[len(ENTRY_HEAD):]
    end = body.find(b"\0")
    if end < 0 or body[end:].strip(b"\0"):
        return None
    try:
        return body[:end].decode("ascii")
    except UnicodeDecodeError:
        return None


def read(raw):
    """(header, lines) of the text file, or None when it is not the file we know."""
    if len(raw) < HEAD or raw[:8] != MAGIC:
        return None
    flags = struct.unpack_from("<4H", raw, 8)
    size, head, toc_size, fixed, data_size, count = struct.unpack_from("<6I", raw, 0x14)
    if flags[1] != 1 or size != len(raw) or head != HEAD or fixed != 0 or count != COUNT or toc_size < count * 8 or \
            HEAD + toc_size + data_size != len(raw):
        return None
    toc, data = raw[HEAD:HEAD + toc_size].translate(INV), raw[HEAD + toc_size:].translate(INV)
    lines, at = [], 0
    for index in range(count):
        offset, length = struct.unpack_from("<II", toc, index * 8)
        if offset != at or offset + length > len(data):
            return None                                           # not laid out line after line: left alone
        lines.append(data[offset:offset + length])
        at += length
    if at != len(data) or toc[count * 8:].strip(b"\0"):
        return None
    return raw[:HEAD], lines


def write(header, lines, toc_size):
    toc, at = bytearray(), 0
    for line in lines:
        toc += struct.pack("<II", at, len(line))
        at += len(line)
    toc += b"\0" * (toc_size - len(toc))
    out = bytearray(header)
    struct.pack_into("<I", out, 0x14, HEAD + toc_size + at)
    struct.pack_into("<I", out, 0x24, at)
    return bytes(out) + bytes(toc).translate(INV) + b"".join(lines).translate(INV)


def wanted(original, switches):
    """{line number: the line to show} for the pairs that are on. `original` are the lines of the player's own file."""
    out = {}
    for key, on in switches.items():
        if not on:
            continue
        for first, last in LINES[key]:
            for index in range(first, last):
                if index in JOBS:
                    out[index] = entry(HELP % JOBS[index])
                    continue
                text = text_of(original[index])
                if not text or text.startswith("Meripo"):
                    continue                                       # the original has no line for it either
                out[index] = original[index]
    return out


def _state(root):
    path = root / STATE
    if not path.exists():
        return {}, None
    raw = path.read_bytes()
    saved = json.loads(raw)
    ours = {index for ranges in LINES.values() for first, last in ranges for index in range(first, last)}
    if not isinstance(saved, dict) or any(not key.isdigit() or int(key) not in ours or not isinstance(pair, list) or len(pair) != 2
                                         for key, pair in saved.items()):
        raise ValueError("Unexpected optional merit menu record")
    return {int(key): (bytes.fromhex(pair[0]), bytes.fromhex(pair[1])) for key, pair in saved.items()}, raw


def _save(root, state, previous):
    payload = json.dumps({str(index): [was.hex(), now.hex()] for index, (was, now) in sorted(state.items())},
                         separators=(",", ":")).encode("ascii")
    if previous is None and payload == b"{}":
        return None
    if payload != previous:
        atomic(root / STATE, payload, digest(previous) if previous is not None else None)
    return payload


def follow(game, backup, switches, write_file=True):
    """Makes the game's merit text follow the switches. Returns (lines written, lines put back)."""
    root = Path(game)
    path = root / REL
    if not path.is_file():
        return 0, 0
    with writer_lock(root):
        state, previous = _state(root)
        raw = path.read_bytes()
        parsed = read(raw)
        if parsed is None:
            return 0, 0
        header, lines = parsed
        toc_size = struct.unpack_from("<I", raw, 0x1C)[0]
        want = {}
        if any(switches.values()):
            source = Path(backup) / REL if backup else None
            original = read(source.read_bytes()) if source is not None and source.is_file() else None
            if original is not None:
                want = wanted(original[1], switches)
        new, after, written, restored = list(lines), {}, 0, 0
        for index in sorted(set(want) | set(state)):
            now = lines[index]
            was, ours = state.get(index, (None, None))
            if index in want:
                if now == want[index]:
                    if was is not None:
                        after[index] = (was, now)                  # ours already: still remembered
                    continue
                # the line as the era has it: what we remembered, unless the file was replaced since (then what is there)
                era = was if was is not None and now == ours else now
                new[index], after[index] = want[index], (era, want[index])
                written += 1
            elif was is not None and now == ours:
                new[index] = was
                restored += 1
            # (a line of ours that somebody replaced since is no longer ours: forgotten)
        if not write_file:
            return written, restored
        if new != lines:
            # before the file: everything that may be ours, so a stop in between never leaves a line we wrote unowned
            previous = _save(root, {**state, **after}, previous)
            atomic(path, write(header, new, toc_size), digest(raw))
        _save(root, after, previous)
    return written, restored


def apply(game, kit, switches):
    """The launcher's step. Returns a line for the log, or None when there was nothing to do."""
    if not game or not os.path.isdir(game):
        return None
    written, restored = follow(game, os.path.join(kit, "dat-backup"), switches)
    if written:
        return "Optional jobs: the game's merit menu shows the jobs that are on (%d lines of text)." % written
    if restored:
        return "Optional jobs: the game's merit menu is the era's again (%d lines of text)." % restored
    return None


def status(game, kit):
    path = Path(game) / REL
    parsed = read(path.read_bytes()) if path.is_file() else None
    if parsed is None:
        return ["%s: not there, or not the file this step knows" % REL]
    out = []
    for key, ranges in LINES.items():
        shown = sum(1 for first, last in ranges for index in range(first, last)
                    if (text_of(parsed[1][index]) or "") and not (text_of(parsed[1][index]) or "").startswith("Meripo"))
        out.append("%s: %d of %d lines have text" % (key, shown, sum(last - first for first, last in ranges)))
    return out


def main(argv):
    action = argv[1] if len(argv) > 1 else "status"
    if len(argv) > 2:
        game = argv[2]
    else:
        with open(os.path.join(KIT, "config.json"), encoding="utf-8-sig") as handle:
            game = json.load(handle).get("ffxi_client_dir", "")
    if action in ("on", "off"):
        print(apply(game, KIT, {key: action == "on" for key in LINES}) or "Optional jobs: the game's merit menu is as it should be.")
    elif action == "status":
        print("\n".join(status(game, KIT)))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
