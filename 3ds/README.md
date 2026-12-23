# XI Forever Offline • New 3DS hardware test

These two previews run separately on New Nintendo 3DS, New Nintendo 3DS XL and New Nintendo 2DS XL. Original 3DS and 2DS models are outside this test. No live character is required.

1. Look for **New 3DS TEST** under the [game releases](https://github.com/Hurami89/xi-forever-offline/releases) or [app releases](https://github.com/Hurami89/xifo-app/releases). Use **XIFO-Hub-3DS.zip** for the game preview or **XIFO-3DS.zip** for the companion. The versioned file on the same release is the same ZIP. If the build is absent, wait for its release checks.
2. Back up your homebrew SD card. Extract the ZIP on a computer. Merge its `3ds` folder into the SD root. Preserve other files, especially saves, credentials and existing game data. Check for a nested `3ds/3ds` if the application is missing.
3. Launch each entry separately from Homebrew Launcher. START exits. On future updates, close both programs and merge the newer ZIP, keeping your saves. The matching builds are created automatically. Copying them to your console is a separate step.

**Test scope** — Start with the controls tour or the offline companion. This preview does not include a playable offline world. Wait for an explicit Hub testing notice before registering, moving characters or testing Hardcore.

## XIFO companion

Start `3ds/XIFO/XIFO.3dsx` from the Homebrew Launcher. Pick your local UTC offset, then use L and R or the six tabs. Weather and the field guide work offline. Try Fishing and Ventures. Their journals live on this SD card. These activities do not deposit items or XP into live characters.

On Me, use a private six-character Armory pairing code or press X to read a resident's saved roster on the same system. Never post codes, SD files or logs. The Armory link lasts for this session.

- **Fishing** starts with a Willow Fishing Rod and Little Worms. Use the arrows to select a spot or tackle. Y changes Auto or Manual. A casts, B stops and X opens the catch log. Follow the lit direction in Manual. Auto catches up on elapsed time for up to seven days.
- **Ventures** works with volunteers, a paired squad or a resident snapshot. Pick up to six mates. Use X to choose a camp, left or right to change it and up or down for duration. Choose the one-minute trial and press A twice to send. X triggers one skillchain at 55% enemy HP or less. A collects the report once the party returns. Close and reopen the app partway through another trip to check recovery.
- Back up the whole `3ds/XIFO` folder to keep your journals. Do not change the system clock during a trip.

## Hub client

Start `3ds/XIFO-Hub/XIFO-Hub.3dsx`. Without data packs it opens a controls tour. Tap the five command tiles to read the in-game controls. Tap the scroll to check for missing startup files. B or START exits. Hold Y during launch to revisit this screen after setup. The tour sends no orders.

For the full launcher, use the [upstream Windows setup tool](https://github.com/hasanzainul10/xi-on-3dswitch/blob/7ab333dee0f0237de29c8ef7bb45353bb48e1b91/tools/setup_3ds.py) to prepare the main data set from your own game installation in a separate staging folder. Use the default main set, include zone packs and leave offline mode off. Copy the resulting `3ds/xinet` and `3ds/xizone` data folders. Use the XIFO-Hub entry as your executable. No retail files or offline world are included. Optionally download [check_sd.py](https://github.com/Hurami89/xi-forever-offline/blob/main/3ds/release/check_sd.py) and run `python check_sd.py --sd E:/` with your SD drive letter on PC. It checks five startup files by size only.

On an unregistered system, choose **Preview a character** for a dry run through the six modes. Try the D-pad and A to change options. B goes back. **Finish preview** returns to Welcome without sending a request or saving a character. Choose **Register this system** only when the service is ready.

After registering, open **Back up characters** and choose **Show my backup code**. Take a photo of the QR code and keep it private: anyone with it can play your characters. If the SD card or the console is lost or broken, choose **Restore characters** on the new one and show the photo to the outer camera, or type the 56 characters. A card moved to another console says its profile is unreadable and offers the same. The old file stays on the card as `xifo-device.bin.old`. Use the restored profile on one console at a time.

When the Hub runs a newer release than this app, the version at the top right says so and the roster opens with an update line. Test builds do not say it.

The official Hub must enable the new 3DS service before registration, character creation or a visit can succeed. An unavailable Hub is expected during early testing. Wait for server readiness before testing any travel. Use a disposable Normal character when enabled. Keep the home launcher open while visiting. Log out before sending the visitor home, then check pickup on the original computer.

In game, open Main Menu and use L or R to reach Forever Offline. Hold or press Y to pin a shortcut. Orders take effect immediately. Gambits lets you inspect and assign existing rule sets, set a party role, review live decisions and adjust member plans on compatible Hubs. Check the server reply after confirmation. Author new rule sets on desktop.

Game integration uses [XI on 3DSwitch](https://github.com/hasanzainul10/xi-on-3dswitch/tree/7ab333dee0f0237de29c8ef7bb45353bb48e1b91), by hasanzainul10 and upstream contributors. The fork and library licenses accompany the binary.

## What to report

Record the model, build version, screen and controls used, expected result and actual result. Note any flicker, cut-off text, missed taps or problems resuming after closing the lid. Test a normal exit and restart, then confirm the journal is still present. Hide player information, codes and network details. Never attach SD files or game data.

For build details see the [release guide](release/README.md).
