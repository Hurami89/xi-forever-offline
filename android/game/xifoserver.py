"""UnNamedKiller's XIFO Server, as it goes into the app (apply.py calls this).

XIFO Server runs a whole XI: Forever Offline world on the phone: it gets Termux, builds the game server there
and gives the phone the launcher's own pages for it (start and stop, rules, bots, players, backups, updates,
an open world). Its files are in android/server exactly as UnNamedKiller sent them (version VERSION). Here they
become one more set of pages in XIFO Hub, with the changes this app needs made as edits that must each match
exactly once, the way apply.py changes XI on Anything: a newer XIFO Server stops here until someone has looked.

What changes:
  - the pages live in XIFO Hub: the app's own fonts, a name of its own for the Termux download, the number of
    the phone tools this app carries in place of an app version (TOOLS), room for the system's bars (this app
    is built for a newer Android than XIFO Server, which draws under them), and the app's own name where
    Android's settings or a problem report are meant;
  - PLAY ON THIS PHONE on the Server card starts the game this app carries in the phone's own world
    (java/com/xifo/servercontrol/PlayHere.java, and LocalWorld.java on the Hub page's side);
  - "Only this phone" is one more way players connect: the world at 127.0.0.1, which needs no Wi-Fi;
  - the phone builds released versions, the ones PC players have, unless its owner switches to the newest work
    (the Updates card). A server that was installed before this keeps following the newest work;
  - a new server starts as "Only this phone";
  - the auction house (Rules) runs the launcher's own simulator, of the version the phone runs (phone_ah.py).
"""
import hashlib
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
SOURCE = "android/server/"
AUTHOR = "UnNamedKiller"
VERSION, CODE = "1.28", 35      # XIFO Server's own version and versionCode (app/AndroidManifest.xml)
REVISION = 2                    # raise with every change here to the phone setup script
TOOLS = CODE * 100 + REVISION   # what the phone tools call themselves: above every XIFO Server versionCode
PACKAGE = "com/xifo/servercontrol/"
PAGES = "com.xifo.servercontrol.MainActivity"
LOCALHOST = "127.0.0.1"

# SHA-256 of every file in android/server: what the edits below were written for. The folder holds nothing else
# but its README.md (SOURCE_ZIP is the archive they came out of, "XIFO-Server-app-source.zip").
SOURCE_ZIP = "1c47baaa6a28a1b0de52cf11dca11860ca903d7d04b4cf933b9fb726df727a14"
FILES = {
    "app/AndroidManifest.xml": "6344c206d00a96a821a3369f897bb0a4e1aa4ba9a36df5ae94a0f17f1dfefda6",
    "app/assets/fonts/FONTS-LICENSE.txt": "f47d1cf71cc39b567cbcc94920f8513ad2fbe5f5c45fbda55f5f8789ce7bd13c",
    "app/src/com/xifo/servercontrol/ApkProvider.java": "0a9132bd50fb0676f557c571c71fe23e754ee545e901ebddde94a69e89c5a343",
    "app/src/com/xifo/servercontrol/CrashCatcher.java": "03f47206e6f2db7d0385c8a70dd8778c8b3fe19dc15e0e56e82e787c71369454",
    "app/src/com/xifo/servercontrol/Icon.java": "8ac4d10eb4ff2fa321feffd98d89e35787add3a007391a2a01e6d4cfebd89864",
    "app/src/com/xifo/servercontrol/Look.java": "a782f35d8dab4bb11fd288d632dad567ed406059391d01169aa8e09eff45e929",
    "app/src/com/xifo/servercontrol/MainActivity.java": "cb7f25e02db8eec4949a902833dc8577bd95a5fe9145f3e11976ddcbf7206e1d",
    "app/src/com/xifo/servercontrol/Notifier.java": "9d5b79bbb4798089d06369c720098985c5574778266517203a47f2ec43b93b00",
    "app/src/com/xifo/servercontrol/SetupKit.java": "2aba6eb87339608c9d3983e5a8081bbb9e0be50f483061b4a40d74a0016d7238",
    "app/src/com/xifo/servercontrol/Termux.java": "cea80f541898ecb6df69b03b546912dd92254876e877d875be88f6df56b8bf71",
    "app/src/com/xifo/servercontrol/UpdateJob.java": "2b0bcab78975cdee38aad4854a2e6e69f966fefae386fe67cdc12195fd2b105a",
    "app/src/com/xifo/servercontrol/UpdateReceiver.java": "4382ad6858a822c7c3a4382da2a9481abdf27b20f106826d69296bda10f7a87d",
    "app/res/drawable-hdpi/ic_stat_xifo.png": "23058e837ca6332807e07fb9114e9092ffb161d85f273d25b48692ea6034bb95",
    "app/res/drawable-mdpi/ic_stat_xifo.png": "3260b5dbf5d6c42bb66db11afb25ad92ea0bfb6d0cf07cbf3cdc587d51b3750c",
    "app/res/drawable-nodpi/bg_dark_fantasy.png": "37bd70517e51f936ebfc3f51a8a72c9dd61cbc426f980948a69194fb0d90f1b7",
    "app/res/drawable-nodpi/bg_frutiger_aero.jpg": "b4389c7df488e262775d376782329640cb7343a338bb63dc0553ca79999bf081",
    "app/res/drawable-nodpi/bg_online_2003.jpg": "118ac913f1b51074b971c3c4df4f477d8cffdc2876096701f18a3da5de4472df",
    "app/res/drawable-nodpi/bg_vanadiel_2006.jpg": "ebea3f292f988dfade522e5b100a1fdfb4d4d7871e18fc808c2c320a82dbd4cd",
    "app/res/drawable-xhdpi/ic_stat_xifo.png": "e4b6c41d0f008ddb071461a7365b1baa76ded1121fac5177ed441a30138ac72e",
    "app/res/drawable-xxhdpi/ic_stat_xifo.png": "7a83cf70b658e8fe9d778316463143d0bc7c56b82805572411f439fbcfab029f",
    "app/res/drawable-xxxhdpi/ic_stat_xifo.png": "6d5662bdd1d23dc4312b630f86458624ee1b8c087c6dfd7f8ec6d6bf000a96e7",
    "server/ah_craft_prices.json": "b3710c5572aec1426947b1cc939590fcbcaa4c6a4b13952cdd5bf69ac624cea3",
    "server/ah_famous_prices.json": "de88ca1d4682861027d4cbda6a9d6367f2a145fd90fc6d8cb12993846afdf66c",
    "server/ah_npc_prices.json": "bc103a358b4fa0e8a1e2cbe86c1c51d9ea449a52efcaa5dc4cf1afcd307ae373",
    "server/launcher_bridge6.py": "268c4ed2a70bab56d83a2120074256197b1795cf29def8ee256c4c7b59f0aefb",
    "server/make_setup.py": "9f74b1b2f58a32f45dc77a06d7befeadf7f11d2bf924bcc701bac9e909f37aeb",
    "server/relay.sh": "d04be20259914eb3527957a8ae0729e69bb8dde59adec3dec0fcb1c33fd94f07",
    "server/setup.template.sh": "db40be6439b72ec8002a11330e7861afa712d1143d143fd119e024567de289fc",
    "server/xifo_accounts.py": "778be6e44a2a87be9fb6663d7772e050de09c2d9d29fe53b75895d3e25e32de3",
    "server/xifo_ah_sim.py": "1c50a23ba6dbfc9f39d2331206522e6e657e6e2040dc4370f769070c0327857b",
    "server/xifo_autosave.py": "a2ac8cb83aca50936afb6ad7f45409db4e2e9667b8ba9c0e4a548d3fe3d8b42d",
    "server/xifo_chars.py": "e90be0db78a3f228106e631780f3a85d71626095fdb23f2493f06e8c21f23c1e",
    "server/xifo_coop.py": "acc6e60f59f72f49c59f46f9c3ef0f488614d81da573c6c389ab1239ef4cce8d",
    "server/xifo_gm.py": "85c4b1ccb97b0511da39f995fe8e5382e13fd9f5c96767d990ae075a3344fedb",
    "server/xifo_gm_queue.lua": "e4b8d732b947a9a209c871d335e88678414692ad1c29a536cd7003f0abb25ce3",
    "server/xifo_perf.py": "11f4fde9a7c8fa5c2b25f556d9ff91ca8a86a752880b24ffe179c3b6f485f84c",
    "server/xifo_rules.py": "e255fd5625ff272bc40f305ccddada33a488b14ddd2364f3e603028c350f5ee8",
    "server/xifo_server_message.lua": "c00fafb1e20f416e3a43367641fb7ebcd3db9b61b3d3486768b179a479753431",
    "server/xifoctl.lua": "255a85c8e4f5dcf7a1bd9051d58487bd54f83f5e69d4c48c1ccf7e8485266035",
    "server/zz_xifo_phone_bot_habits.lua": "0e5790259cad342f042702133d7339680d13b8b55a8e4739766e13e803e2221d",
}
JAVA = ("ApkProvider.java", "CrashCatcher.java", "Icon.java", "Look.java", "MainActivity.java", "Notifier.java",
        "SetupKit.java", "Termux.java", "UpdateJob.java", "UpdateReceiver.java")
OURS = ("PlayHere.java", "PauseTermux.java")       # this app's own, in XIFO Server's package (java/com/xifo/servercontrol)
RES = ("drawable-nodpi/bg_dark_fantasy.png", "drawable-nodpi/bg_frutiger_aero.jpg", "drawable-nodpi/bg_online_2003.jpg",
       "drawable-nodpi/bg_vanadiel_2006.jpg", "drawable-mdpi/ic_stat_xifo.png", "drawable-hdpi/ic_stat_xifo.png",
       "drawable-xhdpi/ic_stat_xifo.png", "drawable-xxhdpi/ic_stat_xifo.png", "drawable-xxxhdpi/ic_stat_xifo.png")
SCRIPT = "xifo-phone-setup.sh"
FONT_NOTICE = "fonts/FONTS-LICENSE.txt"
# the helper files the setup script carries, by their place in server/setup.template.sh (server/make_setup.py)
PARTS = (("@@XIFOCTL_LUA@@", "xifoctl.lua"), ("@@XIFO_ACCOUNTS_PY@@", "xifo_accounts.py"),
         ("@@BOT_HABITS_LUA@@", "zz_xifo_phone_bot_habits.lua"), ("@@XIFO_RULES_PY@@", "xifo_rules.py"),
         ("@@XIFO_COOP_PY@@", "xifo_coop.py"), ("@@XIFO_CHARS_PY@@", "xifo_chars.py"), ("@@XIFO_RELAY_SH@@", "relay.sh"),
         ("@@XIFO_BRIDGE6_PY@@", "launcher_bridge6.py"), ("@@XIFO_SERVMES_LUA@@", "xifo_server_message.lua"),
         ("@@XIFO_GM_PY@@", "xifo_gm.py"), ("@@XIFO_PERF_PY@@", "xifo_perf.py"), ("@@XIFO_GM_LUA@@", "xifo_gm_queue.lua"),
         ("@@XIFO_AUTOSAVE_PY@@", "xifo_autosave.py"), ("@@XIFO_AH_PY@@", "xifo_ah_sim.py"),
         ("@@XIFO_AH_NPC_JSON@@", "ah_npc_prices.json"), ("@@XIFO_AH_FAMOUS_JSON@@", "ah_famous_prices.json"),
         ("@@XIFO_AH_CRAFT_JSON@@", "ah_craft_prices.json"))
# the setup script XIFO Server VERSION carries, before this app's edits: its own packager makes exactly this
SCRIPT_AS_SENT = "b50985b0bf7fc9db7ab52b29a90180766f86e5fa17727e1862ff9233d835d1a3"

# (XIFO Hub) The auction house. XIFO Server 1.28 carries a copy of ah_sim.py that also needs server_spells.py, which the
# phone does not get, so it stops at once; and its copy ages. The phone fetches the launcher's files of its own version
# anyway (get_launcher_kit): ah_sim.py, server_spells.py and the prices come with them, and phone_ah.py runs them.
AH_RUNNER = "phone_ah.py"
AH_EDITS = (
    ("KIT_FILES=('/launcher_*.py' /travel/fast_travel.lua)\n",
     "KIT_FILES=('/launcher_*.py' /travel/fast_travel.lua /ah_sim.py /server_spells.py '/ah_*.json')\n"),
    ('ah_config() {\n    mkdir -p "$AH_DIR"\n',
     'ah_config() {\n    mkdir -p "$AH_DIR"\n'
     '    # (XIFO Hub) the launcher\'s own simulator and prices, of the version this phone runs\n'
     '    cp -f /root/xifo-kit/ah_sim.py /root/xifo-kit/server_spells.py /root/xifo-kit/ah_*prices*.json "$AH_DIR/" 2>/dev/null || true\n'),
    ('"db_name":"xidb"}, open(sys.argv[2],"w"))\' "$XIFO_PASS_FILE" "$AH_DIR/config.json"\n',
     '"db_name":"xidb","server_dir":sys.argv[3]}, open(sys.argv[2],"w"))\' "$XIFO_PASS_FILE" "$AH_DIR/config.json" "$XIFO_SRV"\n'),
    # (9: the database lock. A program that keeps it open would hold up every later command)
    ('run $extra) >> "$XIFO_LOGS/ah.log" 2>&1 </dev/null &\n', 'run $extra) >> "$XIFO_LOGS/ah.log" 2>&1 </dev/null 9>&- &\n'),
)

# What the app must be allowed, beyond what the Hub page and the game need.
PERMISSIONS = (
    ("com.termux.permission.RUN_COMMAND", "",
     "My world on this phone: the app sends its commands to Termux (the player allows it once)"),
    ("android.permission.POST_NOTIFICATIONS", "", "a note when the phone's world has an update"),
    ("android.permission.RECEIVE_BOOT_COMPLETED", "", "that check goes on after the phone was restarted"),
    ("android.permission.REQUEST_INSTALL_PACKAGES", "",
     "Termux comes from Termux's own GitHub page and is handed to Android's installer"),
)


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"XIFO Server changed near {old.strip()[:50]!r}")
    return s.replace(old, new)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(kit, rel):
    """A file of XIFO Server from the kit, which must be the one the edits were written for."""
    path = Path(kit) / SOURCE / rel
    if not path.is_file():
        raise ValueError(f"Expected {SOURCE}{rel} in the kit")
    data = path.read_bytes()
    if FILES.get(rel) != digest(data):
        raise ValueError(f"{SOURCE}{rel} is not XIFO Server {VERSION}'s. Review a different XIFO Server first.")
    return data


# ----- the pages -----
def apk_provider(s):
    # two apps on one phone cannot share this name: XIFO Server itself may be installed beside this app
    return replace(s, '    static final String AUTHORITY = "com.xifo.servercontrol.files";\n',
                   '    static final String AUTHORITY = "com.xiforever.game.termux";\n')


def crash_catcher(s):
    # a report says which app it is from: the version in it is this app's
    return replace(s, '        pw.println("XIFO Server " + version + " " + what + " "\n',
                   f'        pw.println("XIFO Hub " + version + " (XIFO Server {VERSION} pages) " + what + " "\n')


def update_receiver(s):
    return replace(s, '" is on GitHub. Tap to open XIFO Server and update.");\n',
                   '" is on GitHub. Tap to open My world on this phone and update.");\n')


def main_activity(s):
    # A Config override can win even when Rules already shows the wanted value. The save handler
    # normally omits unchanged rows. Let the player reapply just this row without touching its neighbours.
    s = replace(s, '        String key, type, label, desc;\n',
                '        String key, type, label, desc;\n        Switch clearOverride;\n')
    s = replace(s, '                        + ", and that wins. Saving it here takes it out of the Config tab.", 12, AMBER, false);\n'
                   '                d.setPadding(0, 0, 0, dp(8));\n'
                   '                c.addView(d);\n',
                '                        + ". Change the rule or turn on the switch below, then save to remove this override.", 12, AMBER, false);\n'
                '                d.setPadding(0, 0, 0, dp(8));\n'
                '                c.addView(d);\n'
                '                w.clearOverride = switchView();\n'
                '                w.clearOverride.setChecked(false);\n'
                '                w.clearOverride.setText("Use the displayed rule for " + w.label);\n'
                '                w.clearOverride.setTextColor(TEXT);\n'
                '                c.addView(w.clearOverride);\n')
    s = replace(s, '            if (!v.equals(String.valueOf(w.value))) {\n',
                '            if (!v.equals(String.valueOf(w.value)) || (w.clearOverride != null && w.clearOverride.isChecked())) {\n')
    # the app this runs in is built for Android 15 and later, where a page is drawn under the status bar and the
    # gesture bar unless it makes room (XIFO Server alone is built for Android 14 and never met that)
    s = replace(s, '        LinearLayout root = new LinearLayout(this);\n        root.setOrientation(LinearLayout.VERTICAL);\n'
                   '        frame.addView(root,',
                '        LinearLayout root = new LinearLayout(this);\n        root.setOrientation(LinearLayout.VERTICAL);\n'
                '        root.setFitsSystemWindows(true);     // (XIFO Hub) clear of the system\'s bars and the keyboard\n'
                '        frame.addView(root,')
    s = replace(s, '        ScrollView sv = new ScrollView(this);\n        sv.setBackgroundColor(0xFF15171C);\n',
                '        ScrollView sv = new ScrollView(this);\n        sv.setBackgroundColor(0xFF15171C);\n'
                '        sv.setFitsSystemWindows(true);       // (XIFO Hub)\n')
    # where Android's own settings are meant, the app is listed there as XIFO Hub
    for old, new in (
            ('Allow \\"Run commands in Termux environment\\" for XIFO Server.";\n',
             'Allow \\"Run commands in Termux environment\\" for XIFO Hub.";\n'),
            ('"  2. XIFO Server may send commands to Termux");\n', '"  2. XIFO Hub may send commands to Termux");\n'),
            ('            toast("Allow XIFO Server to install apps, then come back here.");\n',
             '            toast("Allow XIFO Hub to install apps, then come back here.");\n'),
            ('Allow \\"Install unknown apps\\" for XIFO Server in Android\'s settings, then tap Get Termux again.");\n',
             'Allow \\"Install unknown apps\\" for XIFO Hub in Android\'s settings, then tap Get Termux again.");\n'),
            ('                + "XIFO Server to install apps the first time.", 14, MUTED, false));\n',
             '                + "XIFO Hub to install apps the first time.", 14, MUTED, false));\n')):
        s = replace(s, old, new)
    # a problem report goes to the project, where both the pages and the app around them are looked after
    for old, new in (
            ('"Report copied. Paste it into your chat with Claude."',
             '"Report copied. Post it in the XI: Forever Offline Discord."'),
            ('        msg.setText("Copy this report and paste it into your chat with Claude, so the cause can be fixed. "\n',
             '        msg.setText("Copy this report and post it in the XI: Forever Offline Discord, so the cause can be fixed. "\n'),
            ('.setMessage("Copy this report and paste it into your chat with Claude, so the cause can be fixed.\\n\\n" + trace)\n',
             '.setMessage("Copy this report and post it in the XI: Forever Offline Discord, so the cause can be fixed.\\n\\n" + trace)\n')):
        s = replace(s, old, new)
    # the fonts the Hub page already carries (apply.py: LOOK)
    for old, new in (("fonts/Selawik-Regular.ttf", "xifo/fonts/Selawik.ttf"),
                     ("fonts/Selawik-Semibold.ttf", "xifo/fonts/Selawik-Semibold.ttf"),
                     ("fonts/Selawik-Bold.ttf", "xifo/fonts/Selawik-Bold.ttf"),
                     ("fonts/Cinzel-Bold.ttf", "xifo/fonts/Cinzel-Bold.ttf")):
        s = replace(s, f'Typeface.createFromAsset(getAssets(), "{old}");\n',
                    f'Typeface.createFromAsset(getAssets(), "{new}");\n')
    # 1.28 offers its own tools whenever the numbers differ. Here only over older ones: a phone that tried a newer
    # test build keeps the newer tools
    s = replace(s, "                boolean older = have != app;\n", "                boolean older = have < app;\n")
    s = replace(s, "                // any other number means the tools came from another build (for example a test script): update them\n", "")
    # "newer phone tools" is about the setup script this app carries, not about the app's own version
    s = replace(s, "            return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;\n",
                f"            return {TOOLS};       // (XIFO Hub) the phone tools this app carries: android/game/xifoserver.py\n")
    s = replace(s, '        box.addView(text("XIFO Server " + versionName() + ". Runs and sets up the XI: Forever Offline '
                   'server on this phone. "\n',
                f'        box.addView(text("XIFO Server {VERSION} by {AUTHOR}, in XIFO Hub " + versionName() + ". Runs and '
                'sets up the XI: Forever Offline server on this phone. "\n')

    # PLAY ON THIS PHONE, and the Updates card's choice between released versions and the newest work
    s = replace(s, '    String fingerprint = "";\n',
                '    String fingerprint = "";\n'
                '    PlayHere playHere;              // (XIFO Hub) PLAY ON THIS PHONE and which versions the phone builds\n')
    s = replace(s, '        actionText = text("", 14, MUTED, false);\n        c.addView(actionText);\n',
                '        actionText = text("", 14, MUTED, false);\n        c.addView(actionText);\n'
                '        playHere = new PlayHere(this, c);\n'
                '''        c.addView(space(14));
        Button termuxBattery = button("Termux battery settings", false);
        termuxBattery.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            android.net.Uri.parse("package:" + Termux.PACKAGE)));
                } catch (android.content.ActivityNotFoundException | SecurityException e) {
                    toast("Open Android Settings, then Apps and Termux to find its battery settings.");
                }
            }
        });
        c.addView(termuxBattery);
        c.addView(space(6));
        c.addView(text("Under Battery usage, allow background activity for Termux so Android can keep the world "
                + "running during long pauses. Your phone may call this Unrestricted.", 13, MUTED, false));
''')
    s = replace(s, '    void updateButtons() {\n        boolean running = "running".equals(state) || "partial".equals(state);\n',
                '    void updateButtons() {\n        boolean running = "running".equals(state) || "partial".equals(state);\n'
                '        if (playHere != null) {\n            playHere.update();\n        }\n')
    # The database may change even when the tools never report success.
    s = replace(s, '        importing = true;\n',
                '        if (!playHere.beforeImport()) return;\n'
                '        importing = true;\n'
                '        playHere.update();\n')
    s = replace(s, '                importing = false;\n',
                '                importing = false;\n'
                '                playHere.update();\n')
    imported_accounts = '                        String acc = between(l, "accounts=", " ");\n'
    s = replace(s, imported_accounts, imported_accounts
                + '                        playHere.imported(!"0".equals(acc));\n')
    s = replace(s, '        u.addView(autoUpdateSwitch);\n',
                '        u.addView(autoUpdateSwitch);\n        playHere.addChannel(u);\n')
    s = replace(s, '                autoUpdateSwitch.setChecked(o.optBoolean("auto"));\n',
                '                autoUpdateSwitch.setChecked(o.optBoolean("auto"));\n'
                '                playHere.channel(o.optString("channel", ""), o.optString("current", ""));\n')

    # "Only this phone": the address 127.0.0.1 as a choice of its own beside "A fixed address"
    s = replace(s, '    static final String[] ADDR_MODES = { "auto", "tailscale", "public", "ipv6", "relay", "fixed" };\n',
                '    static final String[] ADDR_MODES = { "auto", "tailscale", "public", "ipv6", "relay", "fixed", "local" };\n')
    s = replace(s, '            "A relay server (Starlink, shared internet)", "A fixed address" };\n',
                '            "A relay server (Starlink, shared internet)", "A fixed address",\n'
                '            "Only this phone (no Wi-Fi needed)" };\n')
    s = replace(s, '        String mode = o.optString("ipMode", "auto");\n',
                '        String mode = o.optString("ipMode", "auto");\n'
                '        if ("fixed".equals(mode) && PlayHere.HOST.equals(address)) {\n'
                '            mode = "local";             // (XIFO Hub) a world for this phone alone\n'
                '        }\n')
    s = replace(s, '        } else if ("fixed".equals(mode)) {\n            addrMode.setText("Fixed in this app");\n',
                '        } else if ("local".equals(mode)) {\n'
                '            addrMode.setText("Only this phone: the game here plays it, with or without Wi-Fi");\n'
                '        } else if ("fixed".equals(mode)) {\n            addrMode.setText("Fixed in this app");\n')
    s = replace(s, '        String zone = o.optString("zoneip", "");\n',
                '        String zone = o.optString("zoneip", "");\n'
                '        if (playHere != null) {\n'
                '            playHere.zone = zone;       // (XIFO Hub) where the game on this phone has to get to\n'
                '        }\n')
    s = replace(s, 'actionText.setText("Started on " + rest + ". Give the map server a minute before logging in.");',
                'actionText.setText("Started on " + rest + ".");')
    s = replace(s, '        String line = address.isEmpty() ? "" : "xiloader --server " + address;\n',
                '        String line = address.isEmpty() ? "" : "xiloader --server " + address;\n'
                '        if ("local".equals(addrModeNow)) {\n'
                '            line = "Only this phone can play this world: PLAY ON THIS PHONE, on the Status page.";\n'
                '        }\n')
    s = replace(s, '        if ("fixed".equals(mode)) {\n            return "Players connect to the address you type here.";\n        }\n',
                '        if ("local".equals(mode)) {\n'
                '            return "The world is for this phone alone. PLAY ON THIS PHONE on the Status page plays it, and it "\n'
                '                    + "needs no Wi-Fi. Nobody else can join until you choose another way here and restart "\n'
                '                    + "the world.";\n'
                '        }\n'
                '        if ("fixed".equals(mode)) {\n            return "Players connect to the address you type here.";\n        }\n')
    s = replace(s, '        setIp(mode);\n', '        setIp("local".equals(mode) ? PlayHere.HOST : mode);\n')
    s = replace(s, '    void showJoinMessage(String login, String password) {\n',
                '    void showJoinMessage(String login, String password) {\n'
                '        if ("local".equals(addrModeNow)) {      // (XIFO Hub) nobody else can reach 127.0.0.1\n'
                '            toast("This world is for this phone alone right now. To let a friend in, choose how players "\n'
                '                    + "connect (above) and restart the world.");\n'
                '            return;\n'
                '        }\n')
    s = replace(s, '    void confirmHosting(final boolean on) {\n',
                '    void confirmHosting(final boolean on) {\n'
                '        if (on && "local".equals(addrModeNow)) {      // (XIFO Hub) nobody else can reach 127.0.0.1\n'
                '            toast("This world is for this phone alone right now. Choose how players connect first "\n'
                '                    + "(Players), restart the world, then open it.");\n'
                '            setHostSwitch(false);\n'
                '            return;\n'
                '        }\n')
    # why a world is not (yet) open, in words
    s = replace(s, '            } else if ("partial".equals(state)) {\n                stateText.setText("Partly running");\n',
                '            } else if (loading) {\n                stateText.setText("Loading the world\u2026");\n'
                '                stateText.setTextColor(AMBER);\n'
                '            } else if ("partial".equals(state)) {\n                stateText.setText("Partly running");\n')
    s = replace(s, '        state = o.optString("state", "");\n',
                '        state = o.optString("state", "");\n        loading = o.optBoolean("loading", o.optBoolean("mapStarting", false));\n')
    s = replace(s, '    PlayHere playHere; ', '    boolean loading;                // (XIFO Hub) the map server has not said it is ready yet\n    PlayHere playHere; ')
    s = replace(s, '        sb.append("database");\n',
                '        sb.append("database");\n'
                '        if (!o.optString("why", "").isEmpty()) {\n'
                '            sb.append("\\n\\n").append(o.optString("why", ""));\n        }\n')
    return s


EDITS = {"ApkProvider.java": apk_provider, "CrashCatcher.java": crash_catcher, "MainActivity.java": main_activity,
         "UpdateReceiver.java": update_receiver}


def java(kit=KIT):
    """{file name: text} of XIFO Server's pages as they go into the app, and this app's own beside them."""
    out = {}
    for name in JAVA:
        text = read(kit, "app/src/" + PACKAGE + name).decode("utf-8")
        out[name] = EDITS.get(name, lambda s: s)(text)
    for name in OURS:
        if name in out:
            raise ValueError(f"Two files named {name}")
        out[name] = (HERE / "java" / PACKAGE / name).read_text(encoding="utf-8")
    return out


def resources(kit=KIT):
    """{path under res/: bytes}: the looks' pictures and the notification's icon."""
    kinds = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff"}
    out = {}
    for rel in RES:
        data = read(kit, "app/res/" + rel)
        if not data.startswith(kinds[Path(rel).suffix]):
            raise ValueError(f"{SOURCE}app/res/{rel} is not a {Path(rel).suffix[1:]} file")
        out[rel] = data
    return out


# ----- the phone setup script -----
COMMON_OLD = "XIFO_REPO_API=https://api.github.com/repos/Hurami89/xi-forever-offline-server\n"
COMMON_NEW = COMMON_OLD + r'''XIFO_REPO_URL=https://github.com/Hurami89/xi-forever-offline-server
XIFO_CHANNEL_FILE=/root/.xifo-channel             # "dev": build the newest work. Anything else: released versions

# xifo-run starts one xi_map per distinct nonzero zoneport. One survivor
# must not enable Play for characters assigned to a missing instance.
map_count_ok() {
    local need have ports keys key n=0 run="${XIFO_RUN:-}"
    if [ -n "$run" ]; then
        [ ! -e "$run/stop" ] || return 1
        if [ -e "$run/owner" ] || [ -e "$run/programs" ]; then
            # One process for each requested port, in the order recorded by xifo-run.
            # A survivor from a previous start must not stand in for a missing map.
            ports=$(xi_mysql xidb -N -e "SELECT DISTINCT zoneport FROM zone_settings WHERE zoneport <> 0 ORDER BY zoneport;" 2>/dev/null) || return 1
            keys=$(grep '^xi_map-' "$run/programs" 2>/dev/null) || return 1
            [ -n "$ports" ] && [ "$keys" = "$(printf '%s\n' "$ports" | sed 's/^/xi_map-/')" ] || return 1
            while IFS= read -r key; do
                [[ "$key" =~ ^xi_map-[0-9]+$ ]] && program_up "$key" || return 1
                n=$((n + 1))
            done <<< "$keys"
            have=$(pgrep -x -c xi_map) || return 1
            [ "$n" = "$have" ]
            return
        fi
    fi
    # A running world started with older tools has no per-port records.
    need=$(xi_mysql xidb -N -e "SELECT COUNT(DISTINCT zoneport) FROM zone_settings WHERE zoneport <> 0;" 2>/dev/null) || return 1
    have=$(pgrep -x -c xi_map) || return 1
    [[ "$need" =~ ^[1-9][0-9]*$ && "$have" == "$need" ]]
}

# (XIFO Hub) Which code this phone builds: "release", the newest released version (the one PC players have, so
# friends who join match), or "dev", the newest work on GitHub (for testers).
update_channel() {
    if [ "$(head -n 1 "$XIFO_CHANNEL_FILE" 2>/dev/null | tr -d '[:space:]')" = dev ]; then echo dev; else echo release; fi
}

# The newest released version's tag (v0.5.8), by its numbers. Nothing when GitHub can't be reached. (None of
# these three ever fails: the setup stops at the first command that does.)
newest_release() {
    { timeout 60 git ls-remote --tags --refs "$XIFO_REPO_URL" 2>/dev/null || true; } \
        | sed -n 's#^[0-9a-f]*[[:space:]]*refs/tags/\(v[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\)$#\1#p' \
        | sort -V | tail -n 1
}

# The branch the newest work is on, for a server folder that sits on a release (no branch of its own).
dev_branch() {
    local b
    b=$({ timeout 60 git ls-remote --symref "$XIFO_REPO_URL" HEAD 2>/dev/null || true; } \
        | sed -n 's#^ref:[[:space:]]*refs/heads/\([^[:space:]]*\)[[:space:]]*HEAD$#\1#p' | head -n 1) || true
    echo "${b:-dev}"
}

# What the server folder holds: its release (v0.5.8), else the start of its commit. Nothing without a folder.
installed_version() {
    local t
    t=$({ git -C "$XIFO_SRV" tag --points-at HEAD 2>/dev/null || true; } \
        | { grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' || true; } | sort -V | tail -n 1) || true
    if [ -n "$t" ]; then echo "$t"; else git -C "$XIFO_SRV" rev-parse --short HEAD 2>/dev/null || true; fi
}
'''

SOURCE_OLD = r'''get_source() {
    if [ -d "$XIFO_SRV/.git" ]; then
        say "Pulling the latest server code"
        local branch
        branch=$(git -C "$XIFO_SRV" rev-parse --abbrev-ref HEAD)
        git -C "$XIFO_SRV" fetch --depth 1 origin "$branch"
        # Your settings/*.lua files are not tracked by git, so they survive this.
        git -C "$XIFO_SRV" reset --hard FETCH_HEAD
    else
        say "Downloading the server code"
        git clone --depth 1 "$REPO_URL" "$XIFO_SRV"
    fi
'''
SOURCE_NEW = r'''# (XIFO Hub) What a phone starts with. A server that was installed before there was a choice has been building
# the newest work, and keeps doing so. A new one builds released versions, and its world is for this phone alone
# (127.0.0.1) until its owner chooses how players connect.
first_defaults() {
    if [ ! -e "$XIFO_CHANNEL_FILE" ]; then
        if [ -d "$XIFO_SRV/.git" ]; then echo dev > "$XIFO_CHANNEL_FILE"; else echo release > "$XIFO_CHANNEL_FILE"; fi
    fi
    if [ ! -d "$XIFO_SRV/.git" ] && [ ! -e "$XIFO_IP_FILE" ]; then
        echo 127.0.0.1 > "$XIFO_IP_FILE"
    fi
}

get_source() {
    local tag="" branch held
    if [ "$(update_channel)" = release ]; then
        tag=$(newest_release)
        [ -n "$tag" ] || die "Couldn't reach GitHub to find the newest released version. Check the internet connection, then run this again."
    fi
    if [ -d "$XIFO_SRV/.git" ]; then
        # Your settings/*.lua files are not tracked by git, so they survive this.
        if [ -n "$tag" ]; then
            git -C "$XIFO_SRV" fetch --depth 1 origin "+refs/tags/$tag:refs/tags/$tag"
            case "$(installed_version)" in v[0-9]*) held=release ;; *) held=work ;; esac
            if [ "$held" = work ] \
                && [ "$(git -C "$XIFO_SRV" log -1 --format=%ct HEAD)" -gt "$(git -C "$XIFO_SRV" log -1 --format=%ct "refs/tags/$tag")" ]; then
                # never backwards: this phone's database has already been brought up to the newer code it holds
                say "This phone holds newer work than the newest released version ($tag): keeping it until the next release"
            else
                say "Getting version $tag of the server"
                touch "$XIFO_UNFINISHED"      # (until the programs and the database are there too)
                git -C "$XIFO_SRV" reset --hard "refs/tags/$tag"
            fi
        else
            say "Pulling the latest server code"
            branch=$(git -C "$XIFO_SRV" rev-parse --abbrev-ref HEAD)
            if [ "$branch" = HEAD ]; then branch=$(dev_branch); fi     # the folder sits on a release
            git -C "$XIFO_SRV" fetch --depth 1 origin "$branch"
            touch "$XIFO_UNFINISHED"
            git -C "$XIFO_SRV" reset --hard FETCH_HEAD
        fi
    elif [ -n "$tag" ]; then
        say "Downloading version $tag of the server"
        git clone --depth 1 --branch "$tag" "$REPO_URL" "$XIFO_SRV"
    else
        say "Downloading the server code"
        git clone --depth 1 "$REPO_URL" "$XIFO_SRV"
    fi
'''

KIT_OLD = r'''    if git clone --quiet --depth 1 --filter=blob:none --sparse "$CLIENT_URL" "$new" \
        && git -C "$new" sparse-checkout set --no-cone "${KIT_FILES[@]}" \
        && [ -f "$new/launcher_core.py" ] && [ -f "$new/launcher_settings.py" ] && [ -f "$new/launcher_coop.py" ]; then
'''
KIT_NEW = r'''    # (XIFO Hub) the launcher's files of the same release as the server; of the newest work when the server is on it
    local got=0 v try
    v=$(installed_version)
    for try in release newest; do
        rm -rf "$new"
        if [ "$try" = release ]; then
            case "$(update_channel):$v" in release:v[0-9]*) ;; *) continue ;; esac
            git clone --quiet --depth 1 --branch "$v" --filter=blob:none --sparse "$CLIENT_URL" "$new" 2>/dev/null || continue
        else
            git clone --quiet --depth 1 --filter=blob:none --sparse "$CLIENT_URL" "$new" || continue
        fi
        if git -C "$new" sparse-checkout set --no-cone "${KIT_FILES[@]}" \
            && [ -f "$new/launcher_core.py" ] && [ -f "$new/launcher_settings.py" ] && [ -f "$new/launcher_coop.py" ]; then
            got=1
            break
        fi
    done
    if [ "$got" = 1 ]; then
'''

CHECK_OLD = r'''cd "$XIFO_SRV" || { echo '{"ok":false,"error":"The server is not installed."}'; exit 1; }
branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
latest=$(timeout 40 git ls-remote origin "refs/heads/$branch" 2>/dev/null | cut -f1)
if [ -z "$latest" ]; then
    echo '{"ok":false,"error":"Could not reach GitHub to check for updates."}'
    exit 1
fi
info=$(curl -fsS --max-time 15 -H 'Accept: application/vnd.github+json' "$XIFO_REPO_API/commits/$latest" 2>/dev/null)
running=false
pgrep -x xi_map >/dev/null && running=true
auto=false
[ "$(head -n 1 "$XIFO_AUTO_UPDATE_FILE" 2>/dev/null)" = on ] && auto=true
CURRENT=$(git rev-parse HEAD) CURRENT_TIME=$(git log -1 --format=%ct) LATEST="$latest" INFO="$info" \
    RUNNING="$running" AUTO="$auto" BRANCH="$branch" python3 - <<'PY'
import json, os
from datetime import datetime
cur, latest = os.environ["CURRENT"], os.environ["LATEST"]
message, when = "", 0
try:
    c = json.loads(os.environ.get("INFO") or "{}")["commit"]
    message = c["message"].strip().splitlines()[0][:200]
    when = int(datetime.strptime(c["committer"]["date"], "%Y-%m-%dT%H:%M:%SZ").timestamp())
except Exception:
    pass
available = cur != latest
running, auto = os.environ["RUNNING"] == "true", os.environ["AUTO"] == "true"
print(json.dumps({"ok": True, "branch": os.environ["BRANCH"], "current": cur[:7], "currentTime": int(os.environ["CURRENT_TIME"]),
                  "latest": latest[:7], "latestTime": when, "message": message, "available": available,
                  "auto": auto, "running": running, "autoStart": available and auto and not running}))
PY
'''
CHECK_NEW = r'''cd "$XIFO_SRV" || { echo '{"ok":false,"error":"The server is not installed."}'; exit 1; }
# (XIFO Hub) on released versions: the newest release against the one installed. On the newest work: the branch's
# newest commit against the one installed, as before.
channel=$(update_channel)
info=""
if [ "$channel" = release ]; then
    branch=release
    latest=$(newest_release)
    current=$(installed_version)
else
    branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
    if [ "$branch" = HEAD ]; then branch=$(dev_branch); fi
    latest=$(timeout 40 git ls-remote origin "refs/heads/$branch" 2>/dev/null | cut -f1)
    current=$(git rev-parse HEAD)
fi
if [ -z "$latest" ]; then
    echo '{"ok":false,"error":"Could not reach GitHub to check for updates."}'
    exit 1
fi
info=$(curl -fsS --max-time 15 -H 'Accept: application/vnd.github+json' "$XIFO_REPO_API/commits/$latest" 2>/dev/null)
running=false
pgrep -x xi_map >/dev/null && running=true
auto=false
[ "$(head -n 1 "$XIFO_AUTO_UPDATE_FILE" 2>/dev/null)" = on ] && auto=true
unfinished=0
update_unfinished && unfinished=1
UNFINISHED="$unfinished" CHANNEL="$channel" CURRENT="$current" CURRENT_TIME=$(git log -1 --format=%ct) LATEST="$latest" INFO="$info" \
    RUNNING="$running" AUTO="$auto" BRANCH="$branch" python3 - <<'PY'
import json, os, re
from datetime import datetime, timezone
channel, cur, latest = os.environ["CHANNEL"], os.environ["CURRENT"], os.environ["LATEST"]
cur_time = int(os.environ["CURRENT_TIME"])
message, when = "", 0
try:
    c = json.loads(os.environ.get("INFO") or "{}")["commit"]
    message = c["message"].strip().splitlines()[0][:200]
    when = int(datetime.strptime(c["committer"]["date"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
except Exception:
    pass
if channel == "release":
    message = ""
    if re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", cur):
        available = cur != latest
    else:
        # the folder holds work from between releases: it moves to a release that is newer, never backwards
        # (the setup keeps to the same rule), and one whose date GitHub did not give is not offered
        available = when > cur_time
else:
    available = cur != latest
    cur, latest = cur[:7], latest[:7]
if os.environ.get("UNFINISHED") == "1":
    available, message = True, "The last update did not finish. Update now goes on where it stopped."
running, auto = os.environ["RUNNING"] == "true", os.environ["AUTO"] == "true"
print(json.dumps({"ok": True, "channel": channel, "branch": os.environ["BRANCH"], "current": cur,
                  "currentTime": cur_time, "latest": latest, "latestTime": when, "message": message,
                  "available": available, "auto": auto, "running": running,
                  "autoStart": available and auto and not running}))
PY
'''

CONFIG_OLD = r'''        printf '{"ok":true,"auto":%s}\n' "$auto"
        ;;
'''
CONFIG_NEW = r'''        printf '{"ok":true,"auto":%s,"channel":"%s"}\n' "$auto" "$(update_channel)"
        ;;
    update-channel)
        # (XIFO Hub) update-channel [release|dev]: released versions, or the newest work on GitHub (for testers)
        case "${1:-}" in
            release|dev) echo "$1" > "$XIFO_CHANNEL_FILE" ;;
            "") ;;
            *) echo '{"ok":false,"error":"release or dev"}'; exit 1 ;;
        esac
        printf '{"ok":true,"channel":"%s"}\n' "$(update_channel)"
        ;;
'''


# (XIFO Hub) the Rules tab leaves out the Port travel window: it is an add-on of the PC launcher (launcher_port.py)
RULES_EDITS = (
    ('"xitrove_squad_bags": False, "main.MAX_LEVEL": 75,', '"xitrove_squad_bags": False, "port_window": False, "main.MAX_LEVEL": 75,'),
    ('PHONE_HIDDEN = {"xitrove", "main.MAX_LEVEL"', 'PHONE_HIDDEN = {"xitrove", "port_window", "main.MAX_LEVEL"'),
)


# What xifo-run keeps about the programs it started (common.sh). A phone is no PC: Android closes programs of an app in
# the background when it wants their memory or counts too many of them, so a world has to notice, say so and go on.
WATCH = r"""
XIFO_RUN=/root/xifo-state/run                     # what is running (xifo-run), for the status and for starting it again
XIFO_UNFINISHED=/root/.xifo-update-unfinished     # there while an update has new files but not yet its programs

# True when an update brought new files but never finished building: the map program is older than the code it is made of.
# (A finished build always leaves it newer. The mark is set by updates from these tools on; the ages also show an update
# that older tools left behind. Such a map stops at once: it does not know the words the new data files use.)
update_unfinished() {
    [ -e "$XIFO_UNFINISHED" ] && return 0
    [ -x "$XIFO_SRV/xi_map" ] || return 1
    [ -n "$(find "$XIFO_SRV/src/map" "$XIFO_SRV/src/common" -name '*.cpp' -newer "$XIFO_SRV/xi_map" -print -quit 2>/dev/null)" ]
}

# Nobody can play without these three and the database. The search and the friends and chat server are extras: a world
# without them is open, and they are tried again.
core_missing() {
    local name
    for name in xi_connect xi_world xi_map; do
        pgrep -x "$name" >/dev/null || printf ' %s' "$name"
    done
    db_running || printf ' database'
}

program_title() {
    case "$1" in
        xi_map*)    echo "The map server" ;;
        xi_connect) echo "The login server" ;;
        xi_world)   echo "The world server" ;;
        xi_search)  echo "The search server" ;;
        xi_profile) echo "The friends and chat server" ;;
        *)          echo "The database" ;;
    esac
}

# start_program <key>: xi_connect, xi_world... or xi_map-<port>. Run in the server's folder.
start_program() {
    local key="$1" log
    case "$key" in
        xi_map-*)
            log="log/map-server-${key#xi_map-}.log"
            # (the log goes on in the same file: "ready to work" only counts after this point)
            stat -c %s "$log" 2>/dev/null > "$XIFO_RUN/$key.from" || echo 0 > "$XIFO_RUN/$key.from"
            stat -c %d:%i "$log" 2>/dev/null > "$XIFO_RUN/$key.logid" || true
            rm -f "${XIFO_RUN:?}/${key:?}.ready"
            date +%s > "$XIFO_RUN/$key.since"
            if [ "${pause_solo:-0}" = 1 ]; then
                setsid nohup bash -c '
                    export XIFO_PAUSE_CONTROL_SOCKET="/root/xifo-state/pause-$$.ctl"
                    exec ./xi_map "$@"
                ' xifo-map --log "$log" --ip "$zone_addr" --port "${key#xi_map-}" >/dev/null 2>&1 </dev/null 9>&- &
            else
                setsid nohup ./xi_map --log "$log" --ip "$zone_addr" --port "${key#xi_map-}" >/dev/null 2>&1 </dev/null 9>&- &
            fi
            ;;
        *)
            setsid nohup "./$key" --log "log/${key#xi_}-server.log" >/dev/null 2>&1 </dev/null 9>&- &
            ;;
    esac
    echo "$!" > "$XIFO_RUN/$key.pid"
}

program_up() {
    local pid
    case "$1" in
        xi_map-*)
            pid=$(cat "$XIFO_RUN/$1.pid" 2>/dev/null) || return 1
            [[ "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null ;;
        *)        pgrep -x "$1" >/dev/null ;;
    esac
}

# note_stop <key> <exit code> <what now>: into the app's Status page and its Logs.
note_stop() {
    local how line
    case "$2" in
        137) how="was closed by Android" ;;
        129|13[0-9]|14[0-9]|15[0-9]) how="crashed (signal $(($2 - 128)))" ;;
        *)   how="stopped by itself" ;;
    esac
    line="$(program_title "$1") $how at $(date +%H:%M)$3"
    case "$2" in
        137) line="$line Android does this to save memory or when it counts too many background programs. In Android's settings set Battery to Unrestricted for Termux and XIFO Hub, and in Developer options turn on Disable child process restrictions if your phone has it." ;;
        *[!0-9]*|0|127) ;;
        *) line="$line If this began with an update, open Server > Updates and press Update now once more: one that was cut short leaves old programs with new files." ;;
    esac
    echo "$line" > "$XIFO_RUN/why"
    echo "$(date '+%F %T') $line" >> "$XIFO_LOGS/coop.log"
}

# A stop request or a newer start can arrive while the monitor is waiting.
watch_owns_run() {
    [ ! -e "$XIFO_RUN/stop" ] &&
        { [ -z "${owner:-}" ] || [ "$(cat "$XIFO_RUN/owner" 2>/dev/null)" = "$owner" ]; }
}

# Starts again what died. Three times in ten minutes at most: something that cannot run is left off, with the reason.
watch_programs() {
    local key pid rc now tries
    watch_owns_run || return 0
    now=$(date +%s)
    if ! db_running; then
        db_lock
        if ! watch_owns_run; then
            db_unlock
            return 0
        fi
        if ! db_running; then
            if db_start; then
                note_stop database 0 " and was started again."
            else
                note_stop database 0 " and could not be started again. Check the database log."
            fi
        fi
        db_unlock
    fi
    while read -r key; do
        watch_owns_run || return 0
        [ -e "$XIFO_RUN/$key.off" ] && continue
        program_up "$key" && continue
        pid=$(cat "$XIFO_RUN/$key.pid" 2>/dev/null)
        rc=0
        wait "${pid:-0}" 2>/dev/null || rc=$?          # (127: started by another shell, so nobody knows)
        watch_owns_run || return 0
        case "$key" in
            xi_search|xi_profile)
                # an extra: tried again every two minutes (another app's connection can hold its port for a while)
                [ $((now - $(tail -n 1 "$XIFO_RUN/$key.tries" 2>/dev/null || echo 0))) -lt 120 ] && continue
                [ -e "$XIFO_RUN/$key.tries" ] || note_stop "$key" "$rc" ". You can play without it; it is tried again every two minutes."
                echo "$now" >> "$XIFO_RUN/$key.tries"
                watch_owns_run || return 0
                start_program "$key"
                continue
                ;;
        esac
        tries=$(awk -v from="$((now - 600))" '$1 > from' "$XIFO_RUN/$key.tries" 2>/dev/null | wc -l)
        if [ "$tries" -ge 3 ]; then
            touch "$XIFO_RUN/$key.off"
            note_stop "$key" "$rc" ", for the fourth time in ten minutes, so it was left off. Stop and start the world to try again; Logs shows its last lines."
            continue
        fi
        echo "$now" >> "$XIFO_RUN/$key.tries"
        note_stop "$key" "$rc" " and was started again."
        watch_owns_run || return 0
        start_program "$key"
    done < "$XIFO_RUN/programs"
}

# True once every map server has said it is ready. (After ten minutes the log is not waited for any longer.)
maps_ready() {
    local key from log now oldid info since pid socket
    [ -s "$XIFO_RUN/programs" ] || return 0            # (a world that older phone tools started)
    now=$(date +%s)
    for key in $(grep '^xi_map-' "$XIFO_RUN/programs"); do
        [ -e "$XIFO_RUN/$key.ready" ] && continue
        log="$XIFO_SRV/log/map-server-${key#xi_map-}.log"
        from=$(cat "$XIFO_RUN/$key.from" 2>/dev/null)
        since=$(cat "$XIFO_RUN/$key.since" 2>/dev/null)
        # A missing start time is not a ten-minute timeout. A partial write
        # must not reach shell arithmetic and terminate the status command.
        if [[ "$since" =~ ^[1-9][0-9]{0,11}$ ]] && (( now - since > 600 )); then
            touch "$XIFO_RUN/$key.ready"
            continue
        fi
        # A pause socket created by this map process also signals readiness.
        if pid=$(cat "$XIFO_RUN/$key.pid" 2>/dev/null) && [[ "$pid" =~ ^[1-9][0-9]*$ ]]; then
            socket="/root/xifo-state/pause-$pid.ctl"
            if [ -f "$XIFO_RUN/$key.since" ] && [ -S "$socket" ] && [ "$socket" -nt "$XIFO_RUN/$key.since" ]; then
                touch "$XIFO_RUN/$key.ready"
                continue
            fi
        fi
        # No reliable offset means a marker might belong to the previous map.
        [[ "$from" =~ ^(0|[1-9][0-9]{0,17})$ ]] || return 1
        # A rotation replaces the file, while a truncation may keep its inode.
        # When the offset is lost, continue from the beginning on later polls too.
        oldid=$(cat "$XIFO_RUN/$key.logid" 2>/dev/null)
        if info=$(stat -c '%d:%i %s' "$log" 2>/dev/null) &&
            { { [ -n "$oldid" ] && [ "$oldid" != "${info% *}" ]; } || [ "${info##* }" -lt "${from:-0}" ]; }; then
            from=0
            echo 0 > "$XIFO_RUN/$key.from"
        fi
        # Consume the entire tail. With pipefail, grep -q on a busy log can
        # otherwise give tail SIGPIPE after the marker was already found.
        if tail -c "+$((from + 1))" "$log" 2>/dev/null | grep 'ready to work' >/dev/null; then
            touch "$XIFO_RUN/$key.ready"
        else
            return 1
        fi
    done
}
"""


def startup_checks(s):
    """Start, status and Play agree on what a world needs; what dies is started again, and the app says why it died."""
    programs = "xi_connect xi_search xi_profile xi_world xi_map"
    s = replace(s, 'missing=""\nfor s in xi_connect xi_search xi_world xi_map; do',
                f'missing=""\nfor s in {programs}; do')
    s = replace(s, 'if pgrep -x xi_map >/dev/null; then\n    if [ "$bg" = 1 ]; then\n',
                'if pgrep -x xi_map >/dev/null; then\n    if [ "$bg" = 1 ]; then\n' + """        dead=$(core_missing)
        if [ -z "$dead" ] && ! map_count_ok; then
            dead=" xi_map (check the zone ports)"
        fi
        if [ -n "$dead" ]; then
            echo "XIFO_FAILED the world is partly running. Missing:$dead. Check Logs, then stop and restart it."
            exit 1
        fi
""")
    # an update that was cut short: the new files with the old programs would only crash
    s = replace(s, 'db_lock                      # (a command that started the database for itself stops it first)\n',
                """if update_unfinished; then
    why="the last update did not finish, so the world's programs do not match its files yet. Open Server > Updates and press Update now, also when it says up to date. It goes on where it stopped. Keep the phone charging and Termux open until it says it is done. Your characters are safe."
    echo "$why"
    [ "$bg" = 1 ] && echo "XIFO_FAILED $why"
    exit 1
fi
# A crashed last map can leave the rest of a world alive. Keep its
# supervisor state until Stop has ended the old processes.
for s in xi_connect xi_world xi_profile xi_search xi_map; do
    if pgrep -x "$s" >/dev/null; then
        why="the world is still starting or partly running ($s). Check Status, then Stop before starting again."
        echo "$why"
        [ "$bg" = 1 ] && echo "XIFO_FAILED $why"
        exit 1
    fi
done
""" + 'db_lock                      # (a command that started the database for itself stops it first)\n')
    s = replace(s, """for s in xi_connect xi_search xi_profile xi_world; do
    setsid nohup "./$s" --log "log/${s#xi_}-server.log" >/dev/null 2>&1 </dev/null &
done
sleep 2
""", """# (a new owner: what still watches an earlier start sees it and leaves)
rm -rf /root/xifo-state/run
mkdir -p "$XIFO_RUN"
owner="$$-$(date +%s)"
echo "$owner" > "$XIFO_RUN/owner"
for s in xi_connect xi_search xi_profile xi_world; do
    start_program "$s"
    echo "$s" >> "$XIFO_RUN/programs"
done
sleep 2
""")
    s = replace(s, """    setsid nohup ./xi_map --log "log/map-server-$p.log" --ip "$zone_addr" --port "$p" \\
        >/dev/null 2>&1 </dev/null &
""", """    start_program "xi_map-$p"
    echo "xi_map-$p" >> "$XIFO_RUN/programs"
""")
    s = replace(s, """dead=""
for s in xi_connect xi_world xi_map; do
    pgrep -x "$s" >/dev/null || dead="$dead $s"
done
""", """dead=$(core_missing)
# A single surviving map does not cover every character's zone.
if [ -z "$dead" ] && ! map_count_ok; then
    dead=" xi_map"
fi
""")
    s = replace(s, '    for s in xi_connect xi_search xi_profile xi_world xi_map; do pkill -x "$s" 2>/dev/null; done\n',
                '    touch "$XIFO_RUN/stop"\n'
                '    for s in xi_connect xi_search xi_profile xi_world xi_map; do pkill -x "$s" 2>/dev/null; done\n')
    s = replace(s, "    while pgrep -x 'xi_(map|world|connect)' >/dev/null; do\n",
                """    while [ ! -e "$XIFO_RUN/stop" ] && [ "$(cat "$XIFO_RUN/owner" 2>/dev/null)" = "$owner" ]; do
        watch_programs
        watch_owns_run || break
        pgrep -x 'xi_(map|world|connect)' >/dev/null || break
""")
    # Stop: first of all, nothing is started again
    s = replace(s, 'echo "Stopping the server..."\n',
                'echo "Stopping the server..."\nmkdir -p "$XIFO_RUN"\ntouch "$XIFO_RUN/stop"\n')
    # Keep real process flags (even one remaining map counts as a running
    # service for Stop), but only offer Play with the expected map count.
    status = '        XIFO_PROCS="$procs" XIFO_DB="$db" '
    s = replace(s, status, """        map_ok=0
        loading=0
        if [ "$db" = 1 ] && [[ "$procs" == *"xi_map=1 "* ]] && map_count_ok; then
            map_ok=1
            maps_ready || loading=1
        fi
        why=""
        [ -e "$XIFO_RUN/stop" ] || why=$(cat "$XIFO_RUN/why" 2>/dev/null)
        if [ -e "$XIFO_RUN/owner" ] && [ ! -e "$XIFO_RUN/stop" ] && [[ "$procs" != *=1* ]]; then
            why="The world was cut off while it ran: Android closed Termux, or the phone was restarted. Press Start. If it happens again, set Battery to Unrestricted for Termux and XIFO Hub in Android's settings."
        fi
""" + '        XIFO_LOADING="$loading" XIFO_WHY="$why" XIFO_MAPS_OK="$map_ok" ' + status.lstrip())
    # an update marks itself while new files wait for their programs and their database
    s = replace(s, '    setup_database\n    install_ubuntu_helpers\n    install_app_control\n',
                '    setup_database\n    install_ubuntu_helpers\n    install_app_control\n'
                '    rm -f /root/.xifo-update-unfinished\n')
    # The start can still finish after the UI stops polling. Leave the wake lock in place.
    return replace(s, 'echo "XIFO_STARTED still loading after 150 seconds; check the logs"',
                   'echo "Still loading after 150 seconds. Check status and Logs before playing."')


def pause_tools(s):
    bridge = Path(__file__).with_name("xifo_pause.py").read_text(encoding="ascii").rstrip()
    inner = "    cat > /usr/local/bin/xifo-ctl-inner <<'EOF'\n"
    s = replace(s, inner,
                f"    cat > \"$LIB_DIR/xifo_pause.py\" <<'XIFO_PAUSE_PY'\n{bridge}\nXIFO_PAUSE_PY\n" + inner)
    s = replace(s, 'cmd="${1:-status}"\n[ $# -gt 0 ] && shift\n\ncase "$cmd" in\n',
                r'''cmd="${1:-status}"
[ $# -gt 0 ] && shift

# The open-world and address settings cannot change while a lease pins solo mode.
if [ "$cmd" = ip ] || { [ "$cmd" = coop ] && [ "${1:-}" = set ]; }; then
    mkdir -p /root/xifo-state
    exec 8>/root/xifo-state/pause.lock
    if ! flock -n 8; then
        echo '{"ok":false,"error":"Resume the game before changing how players connect."}'
        exit 1
    fi
fi
case "$cmd" in
    pause-bridge)
        exec python3 -I -u "$XIFO_LIB/xifo_pause.py" "$@"
        ;;
''')

    ports = 'ports=$(xi_mysql xidb -N -e "SELECT DISTINCT zoneport FROM zone_settings WHERE zoneport <> 0 ORDER BY zoneport;")\n'
    s = replace(s, ports, "")
    start = "mkdir -p log/alliance-record\n"
    s = replace(s, start, start + ports + r'''pause_solo=0
unset XIFO_PAUSE_ADMISSION_LOCK XIFO_PAUSE_CONTROL_SOCKET
if [ "$zone_addr" = 127.0.0.1 ] &&
        [[ "$ports" =~ ^[0-9]+$ ]] &&
        python3 -I "$XIFO_LIB/xifo_pause.py" solo "$XIFO_IP_FILE"; then
    pause_solo=1
    export XIFO_PAUSE_ADMISSION_LOCK=/root/xifo-state/pause-admission.lock
fi
''')
    s = replace(s, '    local pid now6 was6 n=0\n', '    local pid now6 was6 n=0 pause_dispatch=""\n')
    s = replace(s, '        watch_owns_run || break\n        pgrep', r'''        watch_owns_run || break
        if [ "$pause_solo" = 1 ] && ! kill -0 "$pause_dispatch" 2>/dev/null; then
            python3 -I -u "$XIFO_LIB/xifo_pause.py" serve "$XIFO_IP_FILE" >> "$XIFO_LOGS/pause.log" 2>&1 9>&- &
            pause_dispatch=$!
        fi
        pgrep''')
    s = replace(s, '    done\n    bridge6_stop\n    ah_stop\n}\n',
                '    done\n    [ -z "$pause_dispatch" ] || kill "$pause_dispatch" 2>/dev/null || true\n'
                '    bridge6_stop\n    ah_stop\n}\n')
    return replace(s, '        coop)                         f="$XIFO_LOGS/coop.log" ;;\n',
                   '        coop)                         f="$XIFO_LOGS/coop.log" ;;\n'
                   '        pause)                        f="$XIFO_LOGS/pause.log" ;;\n')


def phone_setup(kit=KIT, edited=True):
    """The setup script the app carries: UnNamedKiller's template with its helper files put in, as his own packager
    (server/make_setup.py) does, then this app's changes. edited=False: exactly what XIFO Server VERSION carries."""
    s = read(kit, "server/setup.template.sh").decode("utf-8")
    for mark, _ in PARTS + (("@@XIFO_TOOLS_VERSION@@", ""),):
        if s.count(mark) != 1:
            raise ValueError(f"XIFO Server's setup template changed near {mark}")
    if edited:
        s = startup_checks(s)
        s = replace(s, COMMON_OLD, COMMON_NEW + WATCH)
        s = replace(s, SOURCE_OLD, SOURCE_NEW)
        s = replace(s, KIT_OLD, KIT_NEW)
        s = replace(s, CHECK_OLD, CHECK_NEW)
        s = replace(s, CONFIG_OLD, CONFIG_NEW)
        s = pause_tools(s)
        for old, new in AH_EDITS:
            s = replace(s, old, new)
        s = replace(s, 'echo "XIFO_UPDATE_DONE $(git -C "$XIFO_SRV" rev-parse --short HEAD)"\n',
                    'echo "XIFO_UPDATE_DONE $(installed_version)"\n')
        # what a phone starts with, before anything is fetched: the tools update and the full setup
        s = replace(s, '    . "$LIB_DIR/common.sh"\n    if pgrep -x xi_map >/dev/null 2>&1 || pgrep -f \'[x]ifo-run\' >/dev/null 2>&1; then\n',
                    '    . "$LIB_DIR/common.sh"\n    first_defaults\n'
                    '    if pgrep -x xi_map >/dev/null 2>&1 || pgrep -f \'[x]ifo-run\' >/dev/null 2>&1; then\n')
        s = replace(s, '    . "$LIB_DIR/common.sh"\n\n    # Keep a copy so xifo-update can rerun the setup later.\n',
                    '    . "$LIB_DIR/common.sh"\n    first_defaults\n\n    # Keep a copy so xifo-update can rerun the setup later.\n')
    s = s.replace("@@XIFO_TOOLS_VERSION@@", str(TOOLS if edited else CODE))
    for mark, name in PARTS:
        part = read(kit, "server/" + name).decode("utf-8").rstrip("\n")
        if mark in part or re.search(r"@@XIFO[A-Z0-9_]*@@|@@BOT_HABITS_LUA@@", part):
            raise ValueError(f"{name} holds a mark of the setup template")
        if edited and name == "xifo_ah_sim.py":
            part = (HERE / AH_RUNNER).read_text(encoding="utf-8").rstrip("\n")
        if edited and name == "xifo_rules.py":
            for old, new in RULES_EDITS:
                part = replace(part, old, new)
        if edited and name == "xifoctl.lua":
            part = replace(part, "state = (all and any) and 'running'",
                           "loading = os.getenv('XIFO_LOADING') == '1',\n        why = os.getenv('XIFO_WHY') or '',\n        "
                           "state = (procs.xi_connect and procs.xi_world and procs.xi_map and os.getenv('XIFO_DB') == '1' "
                           "and os.getenv('XIFO_MAPS_OK') == '1' and os.getenv('XIFO_LOADING') ~= '1') and 'running'")
        s = s.replace(mark, part)
    if not edited and digest(s.encode("utf-8")) != SCRIPT_AS_SENT:
        raise ValueError("The setup script is not put together the way XIFO Server's own packager does it")
    return s


def assets(kit=KIT):
    """{name in the app's assets: bytes}: the setup script and the fonts' notice XIFO Server's pages show."""
    return {SCRIPT: phone_setup(kit).encode("utf-8"), FONT_NOTICE: read(kit, "app/assets/" + FONT_NOTICE)}


def manifest_permissions():
    lines = []
    for name, extra, why in PERMISSIONS:
        lines.append(f"    <!-- {why} -->\n")
        lines.append(f'    <uses-permission android:name="{name}"{extra} />\n')
    lines.append("    <!-- Android 11+: lets the app see that Termux is installed -->\n")
    lines.append('    <queries>\n        <package android:name="com.termux" />\n    </queries>\n')
    return "".join(lines)


def manifest_application():
    """The parts of XIFO Server's own manifest that go inside <application> (android/server/app/AndroidManifest.xml)."""
    return f'''        <!-- My world on this phone: {AUTHOR}'s XIFO Server {VERSION} (android/server). Opened from the Hub page -->
        <activity
            android:name="{PAGES}"
            android:exported="false"
            android:label="My world on this phone"
            android:theme="@android:style/Theme.Material.NoActionBar"
            android:launchMode="singleTask"
            android:configChanges="orientation|screenSize|screenLayout|smallestScreenSize|keyboardHidden|uiMode"
            android:windowSoftInputMode="adjustResize" />
        <!-- every few hours: is there a newer server for the phone's world? -->
        <service
            android:name="com.xifo.servercontrol.UpdateJob"
            android:permission="android.permission.BIND_JOB_SERVICE"
            android:exported="true" />
        <!-- the downloaded Termux, for Android's installer only -->
        <provider
            android:name="com.xifo.servercontrol.ApkProvider"
            android:authorities="com.xiforever.game.termux"
            android:exported="false"
            android:grantUriPermissions="true" />
        <!-- Termux's answer to that check -->
        <receiver
            android:name="com.xifo.servercontrol.UpdateReceiver"
            android:exported="false" />
'''


def check_manifest(kit=KIT):
    """XIFO Server's own manifest still asks for what manifest_* hand on (a newer one may ask for more)."""
    text = read(kit, "app/AndroidManifest.xml").decode("utf-8")
    asked = set(re.findall(r'<uses-permission android:name="([^"]+)"', text))
    known = {name for name, _, _ in PERMISSIONS} | {"android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE",
                                                   "android.permission.WRITE_EXTERNAL_STORAGE"}
    parts = set(re.findall(r'<(activity|service|provider|receiver)\s+android:name="([^"]+)"', text))
    if asked != known or parts != {("activity", ".MainActivity"), ("service", ".UpdateJob"), ("provider", ".ApkProvider"),
                                   ("receiver", ".UpdateReceiver")}:
        raise ValueError("XIFO Server's manifest changed. Review a different XIFO Server first.")
