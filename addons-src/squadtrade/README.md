# squadtrade 1.7 (Ashita v4 addon)

A window for giving gear from **any of your bags** (inventory, Mog Safe 1 and 2, storage, locker, satchel, sack, case, wardrobes 1-8) or your **Trove** to your squad, and putting it on a mate. Worn pieces can be given too.

## Install
Put the whole `squadtrade` folder in `Ashita/addons/` and run `/addon load squadtrade`. To have it every session, add that line to your Ashita startup script. It runs fine next to servermenu and does not need `xifo_ui.lua`.

## Use
- `/sqtrade` (or `/squadtrade`) opens or closes the window. `/sqtrade refresh` asks the server for your mates again.
- **Equip on**: choose a mate, or "Just give it to the squad".
- Each row shows the piece's icon, level, slot, where it is, and "worn" when you have it on. The bag filter picks one bag or everywhere. Its buttons:
  - **Give** runs `!squad give <id>`. Given gear belongs to the whole squad, so every mate can wear it.
  - **Equip** gives the piece, then runs `!squad equip <mate> <id>`. The button is greyed out when that mate's job or level can't use the piece, and the tooltip says why.
- Tick several rows and use **Give ticked** or **Give + equip ticked**. The window sends them one at a time.
- Pieces the squad already has are marked **Given** and cannot be ticked or given again. **Equip** still works on them: it only puts the piece on the mate.
- **Only what <mate> can wear** and **Hide given** narrow the list. "Given" means given through this window, or the server said "already has".
- **Apply now** runs `!squad reapply <slot>`, so new gear shows without calling the mate again. It appears only when the server offers `reapply1`.
- **Quiet chat** keeps the server's answers out of the chat log and shows them at the bottom of the window instead.

## Trove
- The bag drop-down has a **Trove** choice, and "Everywhere" includes it. Scrolls in the Trove show in the Spells view too.
- **Give** or **Equip** on a Trove piece takes one into your inventory, then gives it. If you already carry that item, nothing is taken out: the server gives a carried one.
- If you keep the piece (Rare, or the launcher's keep switch), or the give fails, it is **put back in the Trove** by itself. Only the copy squadtrade took out goes back. If it can't (Trove full, in combat), it stays in your inventory and the window says so.
- The Trove is read when the window opens and on **Refresh**. XITrove doesn't have to be loaded, but Trove has to be on in the world.
- If a transfer times out, check both your inventory and the Trove before trying again. A change of world or character stops the transfer. Refresh the list before choosing another piece.
- A piece the squad consumes loses its augments. The gear list marks augmented items. Only one piece is withdrawn at a time.

## Spells
Press **Spells** at the top. Choose a mate under **For**, or leave it on "All mates".
- The list shows spells of level 18 or above that the mate's main job (or sub job, at its level) can have now and the squad hasn't learned yet. Spells below 18 come by themselves, so they're not listed.
- Each spell shows **Learned**, **scroll in <bag>** with a **Give scroll** button, or **missing: no scroll**. **Give all scrolls you have** gives every scroll you hold for a missing spell. A learned spell belongs to the whole squad.
- Blue magic is listed as "from monsters". It's learned when a squad Blue Mage is out with you and the party defeats a monster that uses it, so there are no scrolls. Summoning isn't listed, because avatars come from your own pacts.
- For a mate that's **out**, the window reads the spells the mate really knows from its sheet, the same list as servermenu's Profile. A spell learned since it was called shows "Learned: call again". For a mate that's away, what the squad has learned comes from `!squad spells`. `/sqtrade spells` prints what the window read from it, if the list looks wrong. When the launcher option "Squad mates learn spells from scrolls" is off, mates know every spell anyway, and the view says nothing is missing.
- Which jobs learn what, and at what level, comes from the **server's** spell list (`server_spells.lua`, made by `python dev/make_squadtrade_spells.py <server folder>`; run it again when the server's spells change). Spells the server lacks, or that no scroll teaches, aren't listed. Scrolls are found by name in all your bags.
- Expansion spells: Zilart, Promathia and Aht Urhgan are listed by default. If your world has others on, type `/sqtrade expansions cop toau wotg` (also `abyssea`, `soa`, `rov`, or `none`). Scholar, Dancer, Geomancer and Rune Fencer show once a mate has that job.

## Server notes
- It only sends commands you could type yourself: `!squad give`, `equip`, `panel`, `spells`, `sheet` and `reapply`, plus `!trove` (`info`, `rows`, `take`, `inv`, `put`, `void`) for the Trove. When the server announces `chan|1`, they go out as the addon channel packet (0x1F0).
- Nothing is moved between bags first: the server takes the piece from wherever it is. Only Trove pieces are taken out.
- It reads the `squadpanel:` lines without blocking them before servermenu sees them.
- Settings and the given list are saved in `config/addons/squadtrade/<character>.cfg`.

## Maintaining the spell list
From the kit root with Python and PyYAML, run `python -B dev/make_squadtrade_spells.py <server-folder> --check` to check the bundled table against the server source. Omit `--check` to regenerate it. Keep `trove_protocol.lua` in sync with `addons-src/XITrove/protocol.lua`.
