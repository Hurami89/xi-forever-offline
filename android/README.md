# XI Forever Offline • Android TEST

**XIFO Hub** is the game itself on an Android phone or tablet, playing on The Hub. It is not the XIFO companion app. The game runs natively on [XI on Anything](https://github.com/ff-on-anything/xi-on-anything/tree/600c9d85b3e7a5c07e7c5de888d909f205f2ee1c) by its contributors, with the Hub's pages in front: link the phone, make characters, bring one over from your PC, back them up, and switch on the add-ons. The same app can run a whole world of your own on the phone and play it there, with no Hub: **My world on this phone**, which is [XIFO Server by UnNamedKiller](server/README.md).

**Status** — a TEST build. The Hub pages and the game have run on a Pixel 8. The app's pages and its Hub requests are tested on a PC against stand-ins, and every build is checked on GitHub. **My world on this phone** is newer and less tried: UnNamedKiller runs it on his own phone as his XIFO Server app, and inside this app its pages are tested less than the rest. XI on Anything calls its own Android port experimental and tested it on a Pixel Fold. Start with a character you can afford to lose: a Hardcore death is as final here as on a PC.

## What you need

- An ARM64 phone or tablet with Vulkan, on Android 10 or later. The game plays in landscape.
- About 15 GB free for the game's files, and Wi-Fi to play on The Hub. A world of your own on the phone needs more room, memory and time: see **My world on this phone** below.
- **XIFO-Hub-Android.apk**. While this is under review it comes from the `android-app` artifact of an **Android Hub release** run under [Actions](https://github.com/Hurami89/xi-forever-offline/actions). Later, look for **Android TEST** under the [game releases](https://github.com/Hurami89/xi-forever-offline/releases). The versioned file beside it is the same APK.

## Install or update

1. Copy the APK to the phone, or download it there, and open it. Android asks once to let that app (Files, Chrome) install unknown apps.
2. An update installs over the app and keeps everything. If Android says the app was not installed, the update was signed with another key than the copy on the phone: review builds made before the project's key was set are like that. Uninstall the app, then install again. That removes the phone's Hub profile and a game downloaded by the app, so show your backup code first. A copy of the game in the `XIFO` folder stays.

## The game's files

The app carries the game's program for one game version (December 2026). The game's data is separate, and you pick one way to get it under **Game files**:

- **Download the game files** fetches the project's own release, about 8 GB down and 15 GB on the phone. Use Wi-Fi and keep the app open. A download that stops carries on where it was at the next press.
- **Use a copy from my PC instead** takes the game your launcher already plays. Connect the phone by USB and choose File transfer. On the phone's storage make a folder named `XIFO`. Copy the `FINAL FANTASY XI` folder into it, and the `PlayOnlineViewer` folder beside it if there is one. Then press **Use the copy in XIFO** and allow All files access. This copy has the era files your launcher put in, and it stays when the app is removed. It is your own game, so never share it.

If the files are another game version than the app's, the page says so. Update the game on your PC, or get a newer app.

## On The Hub

- **Link this phone to The Hub** makes a private profile for the phone. No account or PC is needed.
- **Create character** makes one on The Hub, up to 16, in any mode the Hub offers. A mode cannot be changed afterwards.
- **Play** lists your characters. Pick one and confirm. The game opens and signs in by itself, then shows its character list: choose the same character there. If the Hub refuses the sign-in, the game closes again and the Hub page says why.
- **Back up characters** shows this phone's backup code. Write it down or keep a screenshot somewhere private: anyone with it can play your characters. On a new phone, or after removing the app, choose **Restore characters with a backup code**. The codes are the New 3DS client's, so a code from either works on the other. Use a profile on one device at a time.
- **Bring a character from your PC**: stop the game on the PC, open **Characters** in the launcher with Co-op on, pick the character and press **Play on 3DS/Android...**. The same code works here. Type the 12 characters on the phone within five minutes. Your save at home stays locked during the visit, so keep the launcher open. When you are done, log out in the game, press **Send home**, then let the launcher pick the character up.
- **Play on another world** opens the game's own sign-in screen, for a world you have the address, account and password of. A world on this phone is at `127.0.0.1`.

The app sends The Hub nothing until the server has shown The Hub's own key, and the game checks the same key again when it signs in. If a page says the server did not show The Hub's key, look for a newer app.

## My world on this phone

**My world on this phone**, under **This phone**, runs a whole XI: Forever Offline world on the phone itself, as the launcher does on a PC, and plays it in the same app. It needs no Hub and, once it is set up, no Wi-Fi. These pages are **XIFO Server 1.18 by UnNamedKiller**, built into the app. His files are in [server](server) as he sent them, and [game/xifoserver.py](game/xifoserver.py) lists what was changed to fit them in.

- **Setting up** takes a few hours, once. The pages fetch [Termux](https://github.com/termux/termux-app) from Termux's own GitHub page, ask for what they need, and give you one line to paste into Termux. Termux then installs Ubuntu and a database and builds the game server on the phone. Keep the phone plugged in and Termux open. A big file can need 3 to 4 GB of memory while it builds, so a phone with little memory may not manage it.
- **Start** the world, then press **PLAY ON THIS PHONE** on the Status page. The first time it asks for an account name and makes that account in your world. The game opens and signs in by itself: the app gives the account a new password when it starts a new session, so there is nothing to type.
- An account that was in the world before, or one you also play from a PC: the page asks first, because a PC's saved password stops working once the phone has played that account. For such an account, use **Play on another world** on the app's first page with address `127.0.0.1` and sign in as on a PC.
- A new world is **Only this phone**. It runs at the phone's own address and needs no Wi-Fi. To let your PC or friends in, choose another way under **Players > Players and connecting** (the same Wi-Fi, Tailscale, your internet address and more) and restart the world. The game on the phone then goes the same way as everyone else, so it needs that connection too.
- The phone builds **released versions**, the ones PC players have, so friends who join match, and the pages offer an update when a release comes out. **Follow the newest work (for testers)** under **Updates** builds whatever is newest on GitHub instead. Switching back never puts an older version on the phone: it keeps what it has until the next release.
- The other pages are the launcher's own, made for a phone: world options, bots, rules, server settings, backups to `Download/XIFO-Backups`, logs, GM commands and an open world.
- **Something stops by itself?** Android closes programs of apps in the background. The world starts them again and the Status page says what happened. Set Battery to Unrestricted for Termux and XIFO Hub, and turn on *Disable child process restrictions* in Developer options if your phone has it.
- **XIFO Server installed already?** Its world is the same one. Open My world on this phone, update the phone tools when the page offers it, and play. That world goes on following the newest work and keeps the way players connect. Both apps can stay on the phone.
- The world keeps running in Termux when you leave the app. Press **Stop** on the Status page when you are done.

## Add-ons

The Squads menu with its Orders bar, Gambits, the Trove and other XI: Forever Offline add-ons travel in the app. They run on XI on Anything's own add-on host, which reads Ashita add-ons as they are. That host is new: its authors have loaded add-ons in it and not played with them, and nobody has on a phone. Treat this part as a trial inside a TEST.

- Open **Add-ons** under **This phone** and press **Get the add-on files** once. Every add-on needs Ashita's own libraries. They are Ashita's, so the app does not carry them: it downloads Ashita's archive from [Ashita's own page](https://github.com/AshitaXI/Ashita-v4beta) (about 10 MB) and uses it only when every file in it is the expected one.
- After that the add-ons a PC starts by itself are **On**: Gambits, the Squads menu (`servermenu`), XITrove, squadpass and hcicons. The others the app carries are **Off** until you press them: squadexp, squadtrade, squadpanel, autobox, autora, weather, craftzilla, chocobo (`/chocobo` opens Chocobo Raising) and stinkshell. Each is switched on by the app once; from then on the choice is yours, here or on the game's own Config > Addons page. Both write the same file.
- **Choose from … more** lists Ashita's own add-ons, and any add-on folder you copy into `Android/data/com.xiforever.game/files/data/ashita/addons`. They start off. They were made for a PC: some do nothing on a phone, and one may stop the game from starting. Switch on one at a time. `chatfix` cannot be switched on: it breaks chat on this server.
- In the game, tap the **Squads** button, or type in the chat line: `/menu` (Squads and Orders), `/gambits`, `/trove`.
- **StinkShell**, the public chat with Discord, the XIFO app and the website: switch on `stinkshell`, then wear the green Stinkshell pearl in Linkshell 1 or 2 in the game (`/stink pearl` asks for one). Talk with `/sl` and your words in the chat line, open the panel with `/stink`. Taking the pearl off leaves the room. On a PC the launcher connects it to the room; on the phone the app does, while the game runs. Nothing is sent before you wear the pearl.
- A quick tap presses a button in a window. A window cannot be dragged or scrolled with a finger, and typing into a window needs a keyboard plugged into the phone or paired with it. A mouse does everything.
- The app sets a size for add-on windows once, for the phone's screen. Change it in the game under Config > Interface > Addon Scale. The Squads menu has its own `/menu scale`.
- **Install your own add-on**, on the same page, takes a `.zip` of an Ashita v4 add-on's folder (`myaddon/myaddon.lua` and the rest), or a single `.lua` file, from the phone. It starts off, and the app asks whether to switch it on. Installing it again updates its files. A name the app's or Ashita's add-ons already have is refused, and Windows `.dll`/`.exe` files are left out. An add-on can act for you in the game, so install only ones you trust.
- **Add-ons: off** on that page starts the game without any of them. If the game closes right after it starts, do that first, then tell us which add-on was on.

Add-ons that need the launcher or another PC program beside the game are not in the app: Stinkshell, VanaSync, Ventures in the game, the World monitor, Discord Rich Presence, DLSS 5 and followme. Crystal Boy and Tetra Master are not in it yet.

## Background play

Open **This phone → Background play** and choose where to keep playing when you minimise the game or lock the screen. **The Hub**, **Other worlds**, and **My world on this phone** each start off. Changes apply the next time you open the game.

Use **Return to Game** on the Hub page or gameplay notification to pick up the same session. **Exit Game** closes the client. A world running in Termux keeps running until you stop it from its Status page. Opening Play again while a game is already open takes you back to that game.

Allow XIFO Hub notifications to see the gameplay controls there. If notifications are blocked, Return to Game and Exit Game are still on the Hub page. If your phone often closes background apps, try setting Battery to **Unrestricted** for XIFO Hub and, for a world on this phone, Termux. Android can still close either app. Return to Game is available while the original game session is alive.

## In the game

Controls, settings and files are XI on Anything's, described in [its Android notes](https://github.com/ff-on-anything/xi-on-anything/blob/600c9d85b3e7a5c07e7c5de888d909f205f2ee1c/docs/platforms/android.md): a touch gamepad over the game, a controller if one is connected, and Back as Escape. When the game closes, the Hub page is there again.

The game's log is under **Game log** on the Hub page, and on the phone at `Android/data/com.xiforever.game/files/data/host64.log`. Settings and the `USER` folder are beside it.

## Known limits

- The scene effects of the PC client are not in the Android port.
- Add-ons are a trial (see above). On a phone hcicons shows its party column only: the shields beside names need changes to the game's files that only the PC launcher makes.
- A game downloaded by the app is the plain December 2026 game, without the era files a PC install has. A copy from your PC has them.
- The faster drawing paths of XI on Anything exist for an older game version only. Expect lower frame rates than its notes describe until that changes upstream.
- The download runs only while the app is open.
- Phones are counted with New 3DS systems on The Hub for now: they use the same door.

## What to report

Say the phone model, the Android version, the build version at the bottom of the Hub page, what you pressed, what you expected and what happened. For a problem in the game, add the last lines of **Game log**. Check them for names first, and never post a backup code, a visit code or game files.

The app's own pages are in [game/java](game/java), drawn in the XIFO app's Dark Fantasy look. Every license that travels with the app is under **About and licenses**. For builds, and for a look at the pages on a PC without a phone, see the [release guide](release/README.md).
