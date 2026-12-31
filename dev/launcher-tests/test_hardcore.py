"""Tests for launcher_hardcore.py (no tkinter, no database): python test_hardcore.py [kit folder]"""
import json
import os
import shutil
import sys
import tempfile
import time

KIT = sys.argv[1] if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_hardcore as hc  # noqa: E402

passed = 0


def check(cond, msg):
    global passed
    if not cond:
        raise SystemExit("FAIL: " + msg)
    passed += 1
    print("ok  " + msg)


tmp = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(KIT, "hardcore_profiles.json"), tmp)
    server = os.path.join(tmp, "server")
    os.makedirs(os.path.join(server, "modules", "custom", "lua"))
    p = hc.profiles(tmp)
    check(p[1]["map.EXP_RATE"] == 1.0 and p[2]["map.EXP_RATE"] == 2.0 and p[3]["map.EXP_RATE"] == 3.0, "the three profiles load")
    check(p[2]["main.HOMEPOINT_TELEPORT"] == 0 and p[3]["main.ENABLE_SURVIVAL_GUIDE"] == 0, "Steel and Silver never teleport")
    check(p[1]["main.HOMEPOINT_TELEPORT"] == 1, "Iron keeps teleports")

    mine = {"map.EXP_RATE": 5.0, "bots": True, "bots_online": 42, "crowds_per_zone": 9, "ah_sim": True, "own_thing": 7}
    s = hc.session_rates(tmp, mine, 3)
    check(s["map.EXP_RATE"] == 3.0 and s["bots_online"] == 42 and s["crowds_per_zone"] == 9, "PLAY HARDCORE: profile over yours, bots kept")
    check(s["ah_sim"] is False and s["own_thing"] == 7 and mine["map.EXP_RATE"] == 5.0, "AH sim off; your dict untouched")
    check(hc.session_rates(tmp, {"ah_sim": True}, 4)["ah_sim"] is True and p[4]["map.EXP_RATE"] == 2.5,
          "PLAY RANDOMIZED keeps the auction house simulator; its new rates load")
    check(hc.session_rates(tmp, mine, 0) is mine, "plain PLAY: unchanged")
    # (2026-11-30, Altair) "Spells from scrolls" goes with the character: the world keeps your own value
    for mode in (1, 2, 3, 4):
        check(hc.session_rates(tmp, {"spell_scrolls": False}, mode)["spell_scrolls"] is False and p[mode].get("spell_scrolls") is True,
              f"mode {mode}: the world keeps your own Spells from scrolls (off); the profile's (on) goes to the character")

    # (2026-12-14, Era mode step P1) Era, mode 6: 1x, level cap 75, no Trust quests. The label says
    # never "verified"
    check(hc.ERA == 6 and hc.MODES[6] == "Era" and hc.KEYS[6] == "era" and 5 not in hc.MODES,
          "Era is mode 6 (5 is the Randomized permadeath rates row)")
    check(hc.label(6) == "Era rules" and hc.label(1) == "Iron"
          and not any("verified" in t.lower() for t in [hc.ERA_LABEL] + hc.RULES[6]) and hc.ERA_LABEL in hc.RULES[6][0],
          "Era's label reads 'Era rules' and nothing says verified")
    check(6 not in hc.HARDCORE and 6 in hc.NO_TRADE and 4 not in hc.NO_TRADE, "Era keeps bazaar and delivery restrictions")
    for label, rules in (("Era", hc.RULES[6]), ("Era+", hc.ERA_PLUS_RULES)):
        preview = rules[:4]
        check(any("Trade with Era, Era+, Randomized and bot players" in line for line in preview),
              f"{label} shows direct trade partners during creation")
        check(any("Party only with Era, Era+ and bot players" in line for line in preview),
              f"{label} keeps parties separate from trades")
        check(any("Auction house open" in line and "No bazaars or delivery box" in line for line in rules),
              f"{label} still distinguishes auction house, bazaar and delivery")
    for mode in (1, 2, 3):
        check(any("free linkpearls" in line and "your own squad mates" in line for line in hc.RULES[mode][:4]),
              f"mode {mode} lists the trade exceptions during creation")
    check(any("except Era and Era+" in line for line in hc.RULES[1]), "Iron respects the Era party restriction")
    for mode in (2, 3):
        check(any("Iron, Steel, Silver and Randomized players, squad mates and bots" in line for line in hc.RULES[mode]),
              f"{hc.MODES[mode]} lists allowed party members, including squads and bots")
    check(any("trade with Era and Era+" in line for line in hc.RULES[4][:4]), "Randomized shows the Era trade rule")
    check(all(p[6][k] == 1.0 for k in hc.CHAR_KEYS if k.startswith("map.") and k != "map.ALL_MOBS_GIL_BONUS")
          and p[6]["map.ALL_MOBS_GIL_BONUS"] == 0 and p[6]["main.GIL_RATE"] == 1.0 and p[6]["main.MAX_LEVEL"] == 75
          and p[6]["main.ENABLE_TRUST_QUESTS"] == 0, "Era profile: every rate 1x, level cap 75, no Trust quests")
    era = hc.session_rates(tmp, dict(mine, **{"main.MAX_LEVEL": 99, "main.ENABLE_TRUST_QUESTS": 1, "map.DROP_RATE_MULTIPLIER": 4.0}), 6)
    check(era["map.EXP_RATE"] == 1.0 and era["map.DROP_RATE_MULTIPLIER"] == 1.0 and era["main.MAX_LEVEL"] == 75
          and era["main.ENABLE_TRUST_QUESTS"] == 0 and era.get("ah_sim") == mine.get("ah_sim") and era["bots_online"] == 42 and era["own_thing"] == 7,
          "PLAY ERA: 1x, cap 75, no Trust quests, the auction house simulator is your own switch (2026-12-18: the auction "
          "house is open to Era); your bot choices and other rules kept")
    # (2026-12-18, the user) Era+: Era's world at 2x for what you earn by doing; drops, HQ chance and fame stay 1x
    plus = hc.session_rates(tmp, dict(mine, **{"main.MAX_LEVEL": 99, "map.DROP_RATE_MULTIPLIER": 4.0}), 6, True)
    check(all(plus[k] == 2.0 for k in ("map.EXP_RATE", "main.EXP_RATE", "main.BOOK_EXP_RATE", "map.MOB_GIL_MULTIPLIER", "main.GIL_RATE",
                                       "map.CRAFT_CHANCE_MULTIPLIER", "map.FISHING_SKILL_MULTIPLIER", "map.SKILLUP_CHANCE_MULTIPLIER"))
          and plus["map.DROP_RATE_MULTIPLIER"] == 1.0 and plus["map.CRAFT_HQ_CHANCE_MULTIPLIER"] == 1.0 and plus["main.FAME_RATE"] == 1.0
          and plus["main.MAX_LEVEL"] == 75 and plus["main.ENABLE_TRUST_QUESTS"] == 0,
          "PLAY ERA+: 2x experience, page experience, gil, skills, crafting and fishing; drops, HQ and fame 1x; the rest is Era")
    # (2026-12-19, the user: "lets add fast travel to our new era + mode") Era+ has Home Point and Survival Guide teleports, Era none
    check(plus["main.HOMEPOINT_TELEPORT"] == 1 and plus["main.ENABLE_SURVIVAL_GUIDE"] == 1 and plus["main.MOUNTS"] == 1
          and era["main.MOUNTS"] == 0 and era["main.HOMEPOINT_TELEPORT"] == 0 and era["main.ENABLE_SURVIVAL_GUIDE"] == 0,
          "Era+ has fast travel (Home Points, Survival Guides) and mounts, Era has neither")
    # (2026-12-27 and 29, the user) the optional jobs: your own switch counts for Era+ only, one switch for each pair
    jobs = ("main.ENABLE_SCH_DNC", "main.ENABLE_GEO_RUN")
    for ticked in ((0, 0), (1, 0), (0, 1), (1, 1)):
        world = dict(mine, **dict(zip(jobs, ticked)))
        check(tuple(hc.session_rates(tmp, world, 6, True)[k] for k in jobs) == ticked
              and tuple(hc.session_rates(tmp, world, 6)[k] for k in jobs) == (0, 0),
              f"optional jobs {ticked}: Era+ follows your switches, Era keeps them off")
    check(hc.session_rates(tmp, dict(mine), 1)["ah_sim"] is False, "Iron still has the auction house simulator off")
    hc.add_pending(tmp, None, "Plusy", 6, plus=True)
    hc.add_pending(tmp, None, "Plainy", 6)
    lua = hc.pending_lua(tmp)
    check("name = 'Plusy', mode = 6, plus = 1" in lua and "name = 'Plainy', mode = 6 }" in lua,
          "a waiting Era+ character is written with plus = 1, a plain Era one without")
    hc.save_settings(tmp, dict(hc.settings(tmp), pending=[e for e in hc.settings(tmp)["pending"] if e.get("name") not in ("Plusy", "Plainy")]))
    ek2 = os.path.join(tmp, "erakit")
    os.makedirs(ek2)
    with open(os.path.join(ek2, "hardcore_profiles.json"), "w") as f:
        json.dump({"era": {"rates": {"map.EXP_RATE": 9.0, "main.MAX_LEVEL": 99}}}, f)
    check(hc.profiles(ek2)[6]["map.EXP_RATE"] == 1.0 and hc.profiles(ek2)[6]["main.MAX_LEVEL"] == 75
          and "['map.EXP_RATE'] = 1," in hc.profiles_lua(ek2).split("[6]")[1],
          "Era: a changed profile file can't raise the rates or the cap")
    # (2026-12-15) the Era world: the 75 era, locked, whatever your own rules say
    comfy = dict(mine, **{"main.MOUNTS": 1, "main.HOMEPOINT_TELEPORT": 1, "full_bags": True, "modern_stacks": True,
                          "map.BASE_SPEED": 50, "main.ENABLE_WOTG": 1, "main.JEUNO_OP_WARP": 1, "bots_pass_loot": True,
                          "spell_scrolls": False})
    era = hc.session_rates(tmp, comfy, 6)
    check(era["main.MOUNTS"] == 0 and era["main.HOMEPOINT_TELEPORT"] == 0 and era["main.ENABLE_SURVIVAL_GUIDE"] == 0
          and era["full_bags"] is False and era["modern_stacks"] is False and era["map.BASE_SPEED"] == 40
          and era["main.ENABLE_WOTG"] == 0 and era["main.JEUNO_OP_WARP"] == 0 and era["era_exp"] is True,
          "PLAY ERA: no mounts, warps, full bags or modern stacks; era speed, era content, era exp tables")
    check(era["bots_pass_loot"] is False and era["bots_online"] == 42 and era["spell_scrolls"] is False,
          "PLAY ERA: bots lot on drops like players; your other bot choices and your own Spells from scrolls stay")
    with open(os.path.join(ek2, "hardcore_profiles.json"), "w") as f:
        json.dump({"era": {"rates": {"main.MOUNTS": 1, "full_bags": True}}}, f)
    check(hc.profiles(ek2)[6]["main.MOUNTS"] == 0 and hc.profiles(ek2)[6]["full_bags"] is False,
          "Era: a changed profile file can't bring mounts or full bags back")
    check("session = 6" in hc.world_lua(tmp, session=6) and "session = 0" in hc.world_lua(tmp, session=5),
          "world lua: an Era session is told to the server; 5 is no mode")
    # (2026-12-17) a switch for each kind of visitor
    check(hc.visitors({"hardcore_only": True}) == {0: False, 1: True, 2: True, 3: True, 4: True, 6: True}
          and hc.visitors({}) == {0: True, 1: True, 2: True, 3: True, 4: True, 6: True},
          "visitors: an older hardcore.json (hardcore_only) turns regular characters away, nothing else")
    era_only = hc.set_visitors({}, {0: False, 1: False, 2: False, 3: False, 4: False, 6: True})
    check(era_only["hardcore_only"] is True and hc.describe_visitors(hc.visitors(era_only)) == "Era characters only",
          "visitors: Era only; hardcore_only follows for older servers")
    check(hc.describe_visitors(hc.visitors(hc.set_visitors({}, {6: False}))) == "everyone but Era characters"
          and hc.describe_visitors({m: False for m in hc.VISITOR_KINDS}) == "nobody",
          "visitors: said in a few words")
    saved = hc.settings(tmp)
    hc.save_settings(tmp, hc.set_visitors(saved, {0: True, 1: True, 2: True, 3: True, 4: True, 6: False}))
    check("visitors = { [0] = true, [1] = true, [2] = true, [3] = true, [4] = true, [6] = false }" in hc.world_lua(tmp),
          "world lua: the switches go to the server")
    hc.save_settings(tmp, hc.set_visitors(hc.settings(tmp), {m: True for m in hc.VISITOR_KINDS}))

    hc.add_pending(tmp, server, "Steely", 2)
    hc.add_pending(tmp, server, "steely", 3)
    check(len(hc.settings(tmp)["pending"]) == 1 and hc.settings(tmp)["pending"][0]["mode"] == 3, "pending: one per name, last wins")
    probs = hc.write_server_files(tmp, server, True, "Hurami's World")
    check(probs == [], "server files written")
    folder = os.path.join(server, "modules", "custom", "lua")
    text = open(os.path.join(folder, "hardcore_profiles.lua")).read()
    check("['map.EXP_RATE'] = 2.5" in text and "['main.HOMEPOINT_TELEPORT'] = 0" in text and "bots" not in text, "profiles lua: character keys only")
    check(text.count("['spell_scrolls'] = true") == 6, "profiles lua: every mode (Randomized permadeath row 5, Era row 6) carries its Spells from scrolls rule")
    check("[6] = { ['map.EXP_RATE'] = 1, ['map.DROP_RATE_MULTIPLIER'] = 1," in text and "MAX_LEVEL" not in text,
          "profiles lua: Era's row is [6], 1x, character keys only (the cap is the server's own rule)")
    hc.add_pending(tmp, server, "Eraline", 6, perma=True, rsquad=True)
    check("name = 'Eraline', mode = 6 }" in hc.pending_lua(tmp), "pending: an Era character waits for its first log in as mode 6")
    hc.forget_pending(tmp, ["Eraline"])
    wtext = open(os.path.join(folder, "hardcore_world.lua")).read()
    check("hub = true" in wtext and "Hurami\\'s World" in wtext, "world lua")

    try:
        import lupa.luajit21 as L
        rt = L.LuaRuntime()
        for name in ("hardcore_profiles.lua", "hardcore_world.lua", "hardcore_pending.lua"):
            value = rt.execute(open(os.path.join(folder, name)).read())
            check(value is not None, name + " runs in LuaJIT")
        pend = rt.execute(open(os.path.join(folder, "hardcore_pending.lua")).read())
        check(pend[1]["name"].lower() == "steely" and pend[1]["mode"] == 3, "pending lua content")
    except ImportError:
        print("(lupa not installed: the Lua files were not run)")

    hc.forget_pending(tmp, ["STEELY"])
    check(hc.settings(tmp)["pending"] == [], "pending forgotten once it is hardcore")

    # the announcer
    posted, served = [], {"seq": 0, "lines": []}

    def opener(method, path, body):
        if method == "POST":
            posted.append(body)
            return {"ok": True}
        return served

    out = os.path.join(folder, "hardcore_out.txt")
    now = int(time.time())
    with open(out, "w") as f:
        f.write(f"{now}|milestone|Steely|Steel|WAR|20||Hurami's World\n{now - 9 * 86400}|death|Old|Silver|WHM|30|1d|X\nbroken line\n")
    a = hc.Announcer(tmp, server, "k" * 32, is_open=lambda: True, opener=opener)
    check(a.send_new() == 1 and posted[0]["name"] == "Steely" and posted[0]["level"] == 20, "a new line is sent, an old one is not")
    check(a.send_new() == 0, "nothing sent twice")
    with open(out, "a") as f:
        f.write(f"{now}|death|Silvia|Silver|WHM|30|2d 1h|Hurami's World\n")
    check(a.send_new() == 1 and posted[-1]["extra"] == "2d 1h", "the next line")
    s = hc.settings(tmp); s["share"] = False; hc.save_settings(tmp, s)
    with open(out, "a") as f:
        f.write(f"{now}|milestone|Silvia|Silver|WHM|40||Hurami's World\n")
    check(a.send_new() == 0 and len(posted) == 2, "sharing off: nothing goes online")

    served = {"seq": 5, "lines": [{"seq": 5, "text": "Old (Iron) reached level 10 on WAR."}]}
    check(a.fetch_others() == 0, "first look at the room only notes where it is")
    served = {"seq": 7, "lines": [{"seq": 6, "text": "Bob (Silver) has fallen: THF 50. Rest well."},
                                  {"seq": 7, "text": "Steely (Steel) reached level 20 on WAR in Hurami's World."}]}
    check(a.fetch_others() == 1, "another world's line comes in, this world's own does not")
    lines = open(os.path.join(folder, "hardcore_in.txt")).read().splitlines()
    check(lines == ["6|Bob (Silver) has fallen: THF 50. Rest well."], "hardcore_in.txt")
    a2 = hc.Announcer(tmp, server, "k" * 32, is_open=lambda: False, opener=opener)
    check(a2.fetch_others() == 0, "a world that is not open does not fetch")

    check(hc.survival_text(3 * 86400 + 4 * 3600) == "3d 4h" and hc.survival_text(65) == "1m", "survival text")
    check(hc.parse_out_line("1|start|A|Iron|WAR|1||W")["kind"] == "start", "parse a line")

    # the four mode titles go into a game title list laid out like the real one (ROM/180/78.DAT)
    import struct
    import launcher_client as lc
    game = os.path.join(tmp, "game")
    os.makedirs(os.path.join(game, "ROM", "180"))
    header = bytearray(0x40)
    header[:5] = b"d_msg"
    struct.pack_into("<I", header, 0x20, 0x100)
    body = b"".join(lc._title_entry("Fodderchief Flayer" if i == 1 else ("Eternal Master" if i == 1077 else "")) for i in range(1150))
    with open(os.path.join(game, "ROM", "180", "78.DAT"), "wb") as handle:
        handle.write(bytes(header) + body)
    first = lc.mode_titles(tmp, game)
    data = open(os.path.join(game, "ROM", "180", "78.DAT"), "rb").read()
    check(first and lc._title_text(data, 1081) == "Altana's Wild Card" and lc._title_text(data, 1077) == "Eternal Master",
          "mode titles written into slots 1078 - 1081, the rest untouched")
    check(lc._title_text(data, 1082) == "Keeper of the Bygone Age" and lc._title_text(data, 1083) == "",
          "the Era title in slot 1082 (2026-12-15)")
    check(lc.mode_titles(tmp, game) is None, "mode titles: nothing to do the second time")
    # a game whose list got the four older titles before Era came: only Era's is added
    at = 0x40 + 1082 * lc.TITLE_ENTRY
    old = bytearray(data)
    old[at:at + lc.TITLE_ENTRY] = lc._title_entry("")
    with open(os.path.join(game, "ROM", "180", "78.DAT"), "wb") as handle:
        handle.write(bytes(old))
    added = lc.mode_titles(tmp, game)
    data = open(os.path.join(game, "ROM", "180", "78.DAT"), "rb").read()
    check(added and "Keeper of the Bygone Age" in added and "Forged" not in added and lc._title_text(data, 1082) == "Keeper of the Bygone Age",
          "an older title list gets only the Era title")
    # the mode marks go into an icon sheet laid out like the game's ("ustats" in ROM/0/1.DAT)
    import shutil as _sh
    os.makedirs(os.path.join(game, "ROM", "0"))
    os.makedirs(os.path.join(tmp, "client-patches"), exist_ok=True)
    _sh.copy(os.path.join(KIT, "client-patches", "mode_marks.json"), os.path.join(tmp, "client-patches"))
    body = bytes([0xA1]) + b"menu    ustats  " + struct.pack("<IiiHHIIiiII", 40, 128, 64, 1, 32, 0, 0, 0, 0, 0, 16) \
        + b"3TXD" + struct.pack("<II", 8192, 0x80) + bytes(8192)
    body += bytes(-(16 + len(body)) % 16)
    chunk = b"ustt" + struct.pack("<I", ((16 + len(body)) // 16) << 7 | 0x20) + bytes(8) + body
    other = b"none" + struct.pack("<I", (32 // 16) << 7 | 0x01) + bytes(8) + bytes(16)
    with open(os.path.join(game, "ROM", "0", "1.DAT"), "wb") as handle:
        handle.write(other + chunk + other)
    first = lc.mode_marks(tmp, game)
    data = open(os.path.join(game, "ROM", "0", "1.DAT"), "rb").read()
    sheet = json.load(open(os.path.join(KIT, "client-patches", "mode_marks.json")))
    marks = sheet["cells"]
    start = len(other) + 85
    mark = [m for m in marks if m["name"] == "newplayer"][0]
    offs = lc._cell_offsets(start, mark["row"], mark["col"])
    check(first and b"".join(data[o:o + 16] for o in offs) == bytes.fromhex(mark["dxt3"]) and data[:len(other)] == other
          and data[-len(other):] == other, "mode marks: the new-player mark lands in the ?'s cell, nothing else moves")
    check(lc.mode_marks(tmp, game) is None, "mode marks: nothing to do the second time")
    # (2026-12-18) the six shields have cells and letters of their own; the cells they borrowed are given back
    check([m["name"] for m in marks] == ["newplayer"] and [m["name"] for m in sheet["hd"]["cells"]] == ["newplayer"],
          "mode marks: only the new-player mark is still painted over one of the game's own")
    shields = {"iron", "steel", "silver", "random", "random_perma", "era"}
    check({m["name"] for m in sheet["lent"]} == shields and {m["name"] for m in sheet["hd"]["lent"]} == shields
          and all(m["was"] and all(len(h) == 40 for h in m["was"]) for m in sheet["lent"] + sheet["hd"]["lent"]),
          "mode marks: the six borrowed cells of each sheet are listed to be given back, each with what the shields looked like")
    lent = {m["name"]: (m["row"], m["col"]) for m in sheet["lent"]}
    check(lent["era"] == (0, 1) and lent["random_perma"] == (0, 2) and lent["silver"] == (2, 5),
          "mode marks: link-dead, away and mentor are among the cells given back")
    check(shields <= {m["name"] for m in sheet["hd"]["own"]} and not {(m["row"], m["col"]) for m in sheet["hd"]["own"]}
          & {(m["row"], m["col"]) for m in sheet["hd"]["lent"] + sheet["hd"]["cells"]},
          "mode marks: every shield has a cell of its own, none of them a borrowed one")
    import random as _random
    rolls = [hc.roll_randomized(_random.Random(n)) for n in range(200)]
    check(all(1 <= r["race"] <= 8 and 0 <= r["face"] <= 15 and 0 <= r["size"] <= 2 and r["zone"] in hc.START_ZONES[r["nation"]] for r in rolls)
          and {r["nation"] for r in rolls} == {0, 1, 2}, "Randomized roll: race, face, size, every nation and its starting cities")
    sdir = os.path.join(tmp, "srv")
    os.makedirs(os.path.join(sdir, "settings", "default"))
    open(os.path.join(sdir, "settings", "default", "main.lua"), "w").write("NEW_CHARACTER_CUTSCENE = 1,")
    check(hc._opening_cutscene(sdir), "opening cutscene setting read from the defaults")
    open(os.path.join(sdir, "settings", "main.lua"), "w").write("NEW_CHARACTER_CUTSCENE         = 0,")
    check(not hc._opening_cutscene(sdir), "and the world's own setting wins")
    check(lc.restore_mode_titles(tmp, game) and lc._title_text(open(os.path.join(game, "ROM", "180", "78.DAT"), "rb").read(), 1078) == "",
          "mode titles: the original comes back")
    # (2026-11-24) a deleted character leaves the waiting list (Kandra)
    import sqlite3
    pk = os.path.join(tmp, "prunekit")
    os.makedirs(pk)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE chars(charid INTEGER, accid INTEGER, charname TEXT)")
    db.executemany("INSERT INTO chars VALUES(?, ?, ?)", [(10, 1000, "Livia"), (11, 1000, "Ironhide"), (12, 1000, "Reborn")])
    db.commit()
    hc.add_pending(pk, None, "Kandra", 4)              # Randomized, character deleted, no charid known (the old way)
    hc.add_pending(pk, None, "Livia", 4, 10)           # Randomized, still there
    hc.add_pending(pk, None, "Ironhide", 1)            # Iron, character exists: its charid gets remembered
    hc.add_pending(pk, None, "Futura", 2)              # Steel, not made on the creation screen yet: stays
    hc.add_pending(pk, None, "Reborn", 3)
    hc.prune_pending(pk, db)
    left = {e["name"]: e for e in hc.settings(pk)["pending"]}
    check(set(left) == {"Livia", "Ironhide", "Futura", "Reborn"}, "prune: a deleted Randomized character leaves the list")
    check(left["Ironhide"].get("charid") == 11 and "charid" not in left["Futura"], "prune: a seen character is remembered, an unmade one waits")
    db.execute("DELETE FROM chars WHERE charid = 11")
    db.execute("UPDATE chars SET charid = 99 WHERE charid = 12")   # Reborn deleted and a new Reborn made
    db.commit()
    gone = hc.prune_pending(pk, db)
    left = {e["name"] for e in hc.settings(pk)["pending"]}
    check(set(gone) == {"Ironhide", "Reborn"} and left == {"Livia", "Futura"},
          "prune: a seen Iron character that was deleted leaves, and an old entry doesn't pass to a new character of the same name")
    check("Ironhide" not in hc.pending_lua(pk) and "Futura" in hc.pending_lua(pk), "prune: the server's pending file follows")
    check(hc.prune_pending(pk, db) == [], "prune: nothing more to do the second time")
    # (2026-11-25) Randomized with permadeath and a random squad, asked when it is made
    hc.add_pending(pk, None, "Fated", 4, 50, perma=True, rsquad=True)
    hc.add_pending(pk, None, "Ironfist", 1, perma=True, rsquad=True)  # only Randomized takes the two
    lua = hc.pending_lua(pk)
    check("name = 'Fated', mode = 4, perma = 1, rsquad = 1, charid = 50 }" in lua and "name = 'Ironfist', mode = 1 }" in lua,
          "pending: permadeath and random squad go to the server for a Randomized character only")
    db.execute("CREATE TABLE char_vars(charid INTEGER, varname TEXT, value INTEGER)")
    db.execute("CREATE TABLE accounts_sessions(charid INTEGER)")
    db.executemany("INSERT INTO chars VALUES(?, ?, ?)", [(60, 1000, "Silv"), (61, 1000, "Perma"), (62, 1000, "Plain"), (63, 1000, "Fresh")])
    old = int(__import__("time").time()) - 8 * 86400
    db.executemany("INSERT INTO char_vars VALUES(?, ?, ?)", [(60, "[HC]Mode", 3), (60, "[HC]Dead", old),
                   (61, "[HC]Mode", 4), (61, "[HC]Perma", 1), (61, "[HC]Dead", old),
                   (62, "[HC]Mode", 4), (62, "[HC]Dead", old),
                   (63, "[HC]Mode", 4), (63, "[HC]Perma", 1), (63, "[HC]Dead", old + 7 * 86400)])
    db.commit()
    db.executemany("INSERT INTO chars VALUES(?, ?, ?)", [(64, 1000, "Eraold")])
    db.executemany("INSERT INTO char_vars VALUES(?, ?, ?)", [(64, "[HC]Mode", 6), (64, "[HC]Dead", old)])
    db.commit()
    gone = hc.expire_fallen(db)
    check(sorted(gone) == ["Perma", "Silv"], "fallen: Silver and permadeath Randomized go after 7 days, not a normal Randomized or a recent fall")
    check("Eraold" not in gone, "fallen: an Era character has normal deaths and is never deleted")
    try:
        hc.step_down(db, 64)
        stayed = False
    except RuntimeError as e:
        stayed = "stays Era" in str(e)
    check(stayed, "an Era character can't step down")
    # (2026-12-05) NaturalGhast's character editor: a hardcore character it changed becomes a regular character
    ek = os.path.join(tmp, "editkit")
    os.makedirs(os.path.join(ek, "backups"))
    db.executemany("INSERT INTO chars VALUES(?, ?, ?)", [(70, 1000, "Ironed"), (71, 1000, "Steely"), (72, 1000, "Fallen"),
                   (73, 1000, "Rando"), (74, 1000, "Untouched"), (75, 1000, "Flagged"), (76, 21000005, "Botty"),
                   (77, 1000, "Eraed")])
    db.executemany("INSERT INTO char_vars VALUES(?, ?, ?)", [(70, "[HC]Mode", 1), (71, "[HC]Mode", 2), (71, "[HC]Reset", 105),
                   (72, "[HC]Mode", 3), (72, "[HC]Dead", int(__import__("time").time())), (73, "[HC]Mode", 4),
                   (74, "[HC]Mode", 1), (75, "[HC]Mode", 3), (75, "[HC]Edited", 1), (76, "[HC]Mode", 1),
                   (77, "[HC]Mode", 6)])
    db.commit()
    for n in ("Ironed", "Steely", "Fallen", "Rando", "Botty", "Eraed"):
        open(os.path.join(ek, "backups", n + "-before-editor-20261205-210000.zip"), "w").write("x")
    open(os.path.join(ek, "backups", "Untouched-before-hub-20261205.zip"), "w").write("x")   # another kind of backup
    got = dict(hc.strip_edited(db, ek))
    mode = lambda c: (db.execute("SELECT value FROM char_vars WHERE charid = ? AND varname = '[HC]Mode'", (c,)).fetchone() or [0])[0]
    check(got == {"Ironed": "Iron", "Steely": "Steel", "Flagged": "Silver", "Eraed": "Era"},
          "editor: edited Iron/Steel/Era and a marked Silver become regular")
    check([mode(c) for c in (70, 71, 75, 77)] == [0, 0, 0, 0] and mode(72) == 3 and mode(73) == 4 and mode(74) == 1 and mode(76) == 1,
          "editor: a fallen Silver stays fallen, Randomized and untouched characters and bots keep their mode")
    check(db.execute("SELECT COUNT(*) FROM char_vars WHERE charid = 71 AND varname = '[HC]Reset'").fetchone()[0] == 0
          and db.execute("SELECT COUNT(*) FROM char_vars WHERE charid IN (70, 71) AND varname = '[HC]Edited' AND value = 1").fetchone()[0] == 2,
          "editor: Steel's waiting reset goes, and the mark stays on the character")
    check(hc.strip_edited(db, ek) == [], "editor: each backup is acted on once")
    db.execute("INSERT INTO accounts_sessions VALUES(74)")
    db.execute("INSERT INTO char_vars VALUES(74, '[HC]Edited', 1)")
    db.commit()
    check(hc.strip_edited(db, ek) == [] and mode(74) == 1, "editor: nothing changes while someone is logged in")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{passed} checks passed")
