# XI Forever Offline • Android TEST

**XIFO Hub** is the game itself on an Android phone or tablet, playing on The Hub. It is not the XIFO companion app. The game runs natively on [XI on Anything](https://github.com/ff-on-anything/xi-on-anything/tree/600c9d85b3e7a5c07e7c5de888d909f205f2ee1c) by its contributors, with the Hub's pages in front: link the phone, make characters, bring one over from your PC, back them up.

**Status** — a first TEST build. Its pages and its Hub requests are tested on a PC against stand-ins, and the build is checked on GitHub. Until someone reports otherwise here, it has not run on a real phone. XI on Anything calls its own Android port experimental and tested it on a Pixel Fold. Start with a character you can afford to lose: a Hardcore death is as final here as on a PC.

## What you need

- An ARM64 phone or tablet with Vulkan, on Android 10 or later. The game plays in landscape.
- About 15 GB free for the game's files, and Wi-Fi. There is no offline world on the phone: you play on The Hub.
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
- **Bring a character from your PC**: stop the game on the PC, open **Characters** in the launcher with Co-op on, pick the character and press **Play on 3DS...**. The same code works here. Type the 12 characters on the phone within five minutes. Your save at home stays locked during the visit, so keep the launcher open. When you are done, log out in the game, press **Send home**, then let the launcher pick the character up.
- **Play on another world** opens the game's own sign-in screen, for a world you have the address, account and password of.

The app sends The Hub nothing until the server has shown The Hub's own key, and the game checks the same key again when it signs in. If a page says the server did not show The Hub's key, look for a newer app.

## In the game

Controls, settings and files are XI on Anything's, described in [its Android notes](https://github.com/ff-on-anything/xi-on-anything/blob/600c9d85b3e7a5c07e7c5de888d909f205f2ee1c/docs/platforms/android.md): a touch gamepad over the game, a controller if one is connected, and Back as Escape. When the game closes, the Hub page is there again.

The game's log is under **Game log** on the Hub page, and on the phone at `Android/data/com.xiforever.game/files/data/host64.log`. Settings and the `USER` folder are beside it.

## Known limits

- The scene effects of the PC client are not in the Android port, and add-ons are off, so there are no Squad or Gambits windows yet.
- A game downloaded by the app is the plain December 2026 game, without the era files a PC install has. A copy from your PC has them.
- The faster drawing paths of XI on Anything exist for an older game version only. Expect lower frame rates than its notes describe until that changes upstream.
- The download runs only while the app is open.
- Phones are counted with New 3DS systems on The Hub for now: they use the same door.

## What to report

Say the phone model, the Android version, the build version at the bottom of the Hub page, what you pressed, what you expected and what happened. For a problem in the game, add the last lines of **Game log**. Check them for names first, and never post a backup code, a visit code or game files.

The app's own pages are in [game/java](game/java), drawn in the XIFO app's Dark Fantasy look. Every license that travels with the app is under **About and licenses**. For builds, and for a look at the pages on a PC without a phone, see the [release guide](release/README.md).
