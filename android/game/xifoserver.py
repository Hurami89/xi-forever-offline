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
  - a new server starts as "Only this phone".
"""
import hashlib
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
SOURCE = "android/server/"
AUTHOR = "UnNamedKiller"
VERSION, CODE = "1.16", 23      # XIFO Server's own version and versionCode (app/AndroidManifest.xml)
REVISION = 1                    # raise with every change here to the phone setup script
TOOLS = CODE * 100 + REVISION   # what the phone tools call themselves: above every XIFO Server versionCode
PACKAGE = "com/xifo/servercontrol/"
PAGES = "com.xifo.servercontrol.MainActivity"
LOCALHOST = "127.0.0.1"

# SHA-256 of every file in android/server: what the edits below were written for. The folder holds nothing else
# but its README.md (SOURCE_ZIP is the archive they came out of, "XIFO-Server-app-source.zip").
SOURCE_ZIP = "a8d81a1ef53442c0ad49bbdc0436bf44615992d690416ab69e94e5fe44af83c7"
FILES = {
    "app/AndroidManifest.xml": "7b75e21bc36cf45189a9331405751f90920bdf4bcb5c04fd6644df4ee7c3ef29",
    "app/assets/fonts/FONTS-LICENSE.txt": "f47d1cf71cc39b567cbcc94920f8513ad2fbe5f5c45fbda55f5f8789ce7bd13c",
    "app/src/com/xifo/servercontrol/ApkProvider.java": "0a9132bd50fb0676f557c571c71fe23e754ee545e901ebddde94a69e89c5a343",
    "app/src/com/xifo/servercontrol/CrashCatcher.java": "03f47206e6f2db7d0385c8a70dd8778c8b3fe19dc15e0e56e82e787c71369454",
    "app/src/com/xifo/servercontrol/Icon.java": "8ac4d10eb4ff2fa321feffd98d89e35787add3a007391a2a01e6d4cfebd89864",
    "app/src/com/xifo/servercontrol/Look.java": "a782f35d8dab4bb11fd288d632dad567ed406059391d01169aa8e09eff45e929",
    "app/src/com/xifo/servercontrol/MainActivity.java": "32f53acab841e426056c2e6ca1c0115c5880f342f984004a619f499c46d452ee",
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
    "server/launcher_bridge6.py": "268c4ed2a70bab56d83a2120074256197b1795cf29def8ee256c4c7b59f0aefb",
    "server/make_setup.py": "02f145454d3e8a8f3856e403e449c78def91b09b34d6dde75feb6acfe6a67364",
    "server/relay.sh": "d04be20259914eb3527957a8ae0729e69bb8dde59adec3dec0fcb1c33fd94f07",
    "server/setup.template.sh": "c65cb7a2e682a7c470c0d23591d460b378c5dbc2b126914551a655d30d01be0d",
    "server/xifo_accounts.py": "778be6e44a2a87be9fb6663d7772e050de09c2d9d29fe53b75895d3e25e32de3",
    "server/xifo_chars.py": "e90be0db78a3f228106e631780f3a85d71626095fdb23f2493f06e8c21f23c1e",
    "server/xifo_coop.py": "acc6e60f59f72f49c59f46f9c3ef0f488614d81da573c6c389ab1239ef4cce8d",
    "server/xifo_gm.py": "85c4b1ccb97b0511da39f995fe8e5382e13fd9f5c96767d990ae075a3344fedb",
    "server/xifo_gm_queue.lua": "e4b8d732b947a9a209c871d335e88678414692ad1c29a536cd7003f0abb25ce3",
    "server/xifo_perf.py": "11f4fde9a7c8fa5c2b25f556d9ff91ca8a86a752880b24ffe179c3b6f485f84c",
    "server/xifo_rules.py": "43574b8da1d6ea4752167e99ce2b189d1a6ceeecf23bd7c66cf7659954bb260a",
    "server/xifo_server_message.lua": "c00fafb1e20f416e3a43367641fb7ebcd3db9b61b3d3486768b179a479753431",
    "server/xifoctl.lua": "255a85c8e4f5dcf7a1bd9051d58487bd54f83f5e69d4c48c1ccf7e8485266035",
    "server/zz_xifo_phone_bot_habits.lua": "0e5790259cad342f042702133d7339680d13b8b55a8e4739766e13e803e2221d",
}
JAVA = ("ApkProvider.java", "CrashCatcher.java", "Icon.java", "Look.java", "MainActivity.java", "Notifier.java",
        "SetupKit.java", "Termux.java", "UpdateJob.java", "UpdateReceiver.java")
OURS = ("PlayHere.java",)       # this app's own, in XIFO Server's package (java/com/xifo/servercontrol)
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
         ("@@XIFO_GM_PY@@", "xifo_gm.py"), ("@@XIFO_PERF_PY@@", "xifo_perf.py"), ("@@XIFO_GM_LUA@@", "xifo_gm_queue.lua"))
# the setup script XIFO Server VERSION carries, before this app's edits: its own packager makes exactly this
SCRIPT_AS_SENT = "78e42b0f5293c2c0560a78b1b46344deb3512510543ccc45907d26b8d13c1698"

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
                '        playHere = new PlayHere(this, c);\n')
    s = replace(s, '    void updateButtons() {\n        boolean running = "running".equals(state) || "partial".equals(state);\n',
                '    void updateButtons() {\n        boolean running = "running".equals(state) || "partial".equals(state);\n'
                '        if (playHere != null) {\n            playHere.update();\n        }\n')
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
                git -C "$XIFO_SRV" reset --hard "refs/tags/$tag"
            fi
        else
            say "Pulling the latest server code"
            branch=$(git -C "$XIFO_SRV" rev-parse --abbrev-ref HEAD)
            if [ "$branch" = HEAD ]; then branch=$(dev_branch); fi     # the folder sits on a release
            git -C "$XIFO_SRV" fetch --depth 1 origin "$branch"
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
CHANNEL="$channel" CURRENT="$current" CURRENT_TIME=$(git log -1 --format=%ct) LATEST="$latest" INFO="$info" \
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


def phone_setup(kit=KIT, edited=True):
    """The setup script the app carries: UnNamedKiller's template with its helper files put in, as his own packager
    (server/make_setup.py) does, then this app's changes. edited=False: exactly what XIFO Server VERSION carries."""
    s = read(kit, "server/setup.template.sh").decode("utf-8")
    for mark, _ in PARTS + (("@@XIFO_TOOLS_VERSION@@", ""),):
        if s.count(mark) != 1:
            raise ValueError(f"XIFO Server's setup template changed near {mark}")
    if edited:
        s = replace(s, COMMON_OLD, COMMON_NEW)
        s = replace(s, SOURCE_OLD, SOURCE_NEW)
        s = replace(s, KIT_OLD, KIT_NEW)
        s = replace(s, CHECK_OLD, CHECK_NEW)
        s = replace(s, CONFIG_OLD, CONFIG_NEW)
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
