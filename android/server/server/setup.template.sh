#!/usr/bin/env bash
# =============================================================================
#  XI: Forever Offline - run the server on an Android phone
#  (Termux + Ubuntu through proot-distro, server built from source on the phone)
#
#  First time, in Termux:
#      termux-setup-storage                       (allow Termux to read Downloads)
#      bash ~/storage/downloads/xifo-phone-setup.sh
#
#  After setup, in Termux:
#      xifo-start [PHONE_IP]   start the server (CTRL+C stops it again)
#      xifo-stop               stop it from another Termux session
#      xifo-update             pull Hurami's latest changes, rebuild, update the DB
#      xifo-shell              open a shell in the server folder inside Ubuntu
#      xifo-import [file]      bring your PC world over (a database backup from the client, or
#                              xifo-world-*.zip from Export-XIFOWorld.ps1; newest in Downloads by default)
#      xifo-ctl                what the XIFO Server app runs (status, start, stop, settings)
#
#  Running this file again is safe: it picks up where it left off, and
#  updates the server if it is already installed.
# =============================================================================
set -euo pipefail

REPO_URL="https://github.com/Hurami89/xi-forever-offline-server"
CLIENT_URL="https://github.com/Hurami89/xi-forever-offline"   # the PC launcher: the Rules tab runs its rule code
# the launcher's Python files (its rules and its open-world hosting import more of them as they need them)
KIT_FILES=('/launcher_*.py' /travel/fast_travel.lua)
DISTRO="ubuntu"
LIB_DIR="/usr/local/lib/xifo"          # inside Ubuntu
SERVER_BINS=(xi_connect xi_search xi_profile xi_world xi_map)

# (2026-12-21) the XIFO Server app shows the setup's progress: each step goes into a file it reads through Termux
# (~/.xifo/progress in Termux, the same file at /mnt/xifo/progress inside Ubuntu). Empty: not written (xifo-update).
PROGRESS=""
XIFO_TOOLS_VERSION=@@XIFO_TOOLS_VERSION@@     # the app that carries this script (its versionCode)
progress() { [ -n "$PROGRESS" ] && printf '%s %s\n' "$(date +%s)" "$*" >> "$PROGRESS" 2>/dev/null; return 0; }
progress_start() {   # Termux side: a new progress file, and a FAILED line if the script stops on an error
    mkdir -p "$HOME/.xifo"
    PROGRESS="$HOME/.xifo/progress"
    : > "$PROGRESS"
    progress "START $*"
    trap 'rc=$?; if [ "$rc" != 0 ] && ! tail -n 1 "$PROGRESS" 2>/dev/null | grep -q " FAILED:"; then progress "FAILED: the setup stopped (code $rc). Scroll up in Termux to see why, then start it again: it picks up where it left off."; fi' EXIT
}

say()  { progress "$*"; printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!  %s\033[0m\n' "$*" >&2; }
die()  { progress "FAILED: $*"; printf '\033[1;31mXX  %s\033[0m\n' "$*" >&2; exit 1; }

# -----------------------------------------------------------------------------
#  Part 1: runs in Termux
# -----------------------------------------------------------------------------
termux_main() {
    command -v pkg >/dev/null 2>&1 \
        || die "Run this in the Termux app (F-Droid or GitHub version), not inside Ubuntu."
    progress_start setup
    # first, so the XIFO Server app can follow the setup from here on (it used to be switched on at the end)
    allow_external_apps

    say "Updating Termux packages"
    pkg update -y
    pkg upgrade -y -o Dpkg::Options::=--force-confnew
    pkg install -y proot-distro util-linux

    # Keeps Android from putting Termux to sleep during the long build.
    termux-wake-lock 2>/dev/null || true

    if ! proot-distro login "$DISTRO" -- true >/dev/null 2>&1; then
        say "Installing Ubuntu inside Termux"
        proot-distro install "$DISTRO"
    fi

    local stage="$HOME/.xifo" self
    mkdir -p "$stage"
    self=$(readlink -f "$0")
    [ "$self" = "$stage/setup.sh" ] || cp "$self" "$stage/setup.sh"

    say "Switching into Ubuntu to build the server (this is the long part)"
    proot-distro login "$DISTRO" --bind "$stage:/mnt/xifo" -- bash /mnt/xifo/setup.sh --inside

    install_termux_helpers
    allow_external_apps
    echo "$XIFO_TOOLS_VERSION" > "$stage/tools-version"
    termux-wake-unlock 2>/dev/null || true

    say "All done"
    progress "DONE"
    cat <<'EOF'

  Start the server:   xifo-start  (or the Start button in the XIFO Server app)
  Stop it:            CTRL+C in that session (or run xifo-stop in another one)
  Update it later:    xifo-update

  On your PC, point the game at the phone's Wi-Fi address instead of 127.0.0.1
  (xifo-start prints the address and the xiloader line to use).
EOF
}

# (2026-12-21) --tools: only the phone tools this script carries (the app's commands, the helpers, the launcher's
# rule files), for a newer XIFO Server app. No package updates and no rebuild: a minute or two. The server must be
# stopped, because its start script is among the files written again.
termux_tools() {
    command -v pkg >/dev/null 2>&1 \
        || die "Run this in the Termux app (F-Droid or GitHub version), not inside Ubuntu."
    progress_start tools
    allow_external_apps
    proot-distro login "$DISTRO" -- true >/dev/null 2>&1 \
        || die "The server isn't installed yet: run the full setup first."
    local stage="$HOME/.xifo" self
    self=$(readlink -f "$0")
    [ "$self" = "$stage/setup.sh" ] || cp "$self" "$stage/setup.sh"
    say "Updating the phone tools"
    proot-distro login "$DISTRO" --bind "$stage:/mnt/xifo" -- bash /mnt/xifo/setup.sh --inside-tools
    install_termux_helpers
    echo "$XIFO_TOOLS_VERSION" > "$stage/tools-version"
    say "The phone tools are up to date"
    progress "DONE"
}

install_termux_helpers() {
    local bin="$PREFIX/bin" sh="$PREFIX/bin/bash"

    cat > "$bin/xifo-start" <<EOF
#!$sh
termux-wake-lock 2>/dev/null || true
xifo-ctl foreground "\$@"
termux-wake-unlock 2>/dev/null || true
EOF

    cat > "$bin/xifo-stop" <<EOF
#!$sh
proot-distro login $DISTRO -- /usr/local/bin/xifo-halt
termux-wake-unlock 2>/dev/null || true
EOF

    cat > "$bin/xifo-update" <<EOF
#!$sh
# Update the server now, in this window (the app's Update button does the same in the background)
xifo-ctl _update-worker
EOF

    # xifo-import [file]: bring the PC's world over. With no file: the newest backup in Downloads
    # (xifo-world-*.zip from Export-XIFOWorld.ps1, or a database backup: *.sql, *.sql.gz, xidb*.zip).
    printf '#!%s\n' "$sh" > "$bin/xifo-import"
    cat >> "$bin/xifo-import" <<'EOF'
set -uo pipefail
src="${1:-}"
if [ -z "$src" ]; then
    src=$(ls -t "$HOME"/storage/downloads/xifo-world-*.zip "$HOME"/storage/downloads/*.sql \
        "$HOME"/storage/downloads/*.sql.gz "$HOME"/storage/downloads/xidb*.zip 2>/dev/null | head -n 1)
fi
if [ -z "$src" ] || [ ! -f "$src" ]; then
    echo "No database backup found in Downloads (a .sql, .sql.gz, xidb*.zip or xifo-world-*.zip)."
    [ -d "$HOME/storage" ] || echo "Run termux-setup-storage first, so Termux can see your Downloads."
    echo "Or give the file: xifo-import /path/to/backup"
    exit 1
fi
echo "Importing $src"
stage="$HOME/.xifo/import"
rm -rf "$stage"
mkdir -p "$stage"
name=$(basename "$src")
cp "$src" "$stage/$name" || exit 1
termux-wake-lock 2>/dev/null || true
proot-distro login ubuntu --bind "$stage:/mnt/xifo-import" -- /usr/local/bin/xifo-import-inner "/mnt/xifo-import/$name" ${2:+"$2"}
rc=$?
termux-wake-unlock 2>/dev/null || true
rm -rf "$stage"
exit $rc
EOF

    cat > "$bin/xifo-shell" <<EOF
#!$sh
proot-distro login $DISTRO -- bash -c 'cd /root/xi-forever-offline-server && exec bash -l'
EOF

    # xifo-ctl: what the XIFO Server app runs (through Termux's RUN_COMMAND).
    printf '#!%s\n' "$sh" > "$bin/xifo-ctl"
    cat >> "$bin/xifo-ctl" <<'EOF'
# Called by the XIFO Server app. Also works by hand: xifo-ctl status | start | stop | restart | log map
DISTRO=ubuntu
STAGE="$HOME/.xifo"
mkdir -p "$STAGE"
RUNLOG="$STAGE/run.log"
DL="$HOME/storage/downloads"

# Download/XIFO-Backups, bound into Ubuntu at /mnt/xifo-backups (needs termux-setup-storage)
BINDS=()
if [ -d "$DL" ]; then
    mkdir -p "$DL/XIFO-Backups" 2>/dev/null
    if [ -d "$DL/XIFO-Backups" ]; then
        BINDS=(--bind "$(realpath "$DL/XIFO-Backups"):/mnt/xifo-backups")
    fi
fi

# The character save folder: a path inside the phone's storage, picked in the app (xifo-ctl folder set <path>).
# Bound into Ubuntu at /mnt/xifo-characters. Needs termux-setup-storage.
SHARED="$HOME/storage/shared"
CHARS_REL="Download/XIFO-Characters"
[ -f "$STAGE/char-folder" ] && CHARS_REL=$(head -n 1 "$STAGE/char-folder" | tr -d '\r')
CHARS_BOUND=0
if [ -d "$SHARED" ] && [ -n "$CHARS_REL" ]; then
    mkdir -p "$SHARED/$CHARS_REL" 2>/dev/null
    if [ -d "$SHARED/$CHARS_REL" ]; then
        BINDS+=(--bind "$(realpath "$SHARED/$CHARS_REL"):/mnt/xifo-characters")
        CHARS_BOUND=1
    fi
fi

inner() {
    # base64 each argument (with an x in front, so an empty one survives): proot-distro may join them
    # into one shell line, and a setting like "Billy's Phone" must arrive as it was typed.
    local enc=() a
    for a in "$@"; do
        enc+=("x$(printf '%s' "$a" | base64 | tr -d '\n')")
    done
    proot-distro login "$DISTRO" "${BINDS[@]}" "${EXTRA[@]}" -- /usr/local/bin/xifo-ctl-inner "${enc[@]}"
}

start_server() {
    termux-wake-lock 2>/dev/null || true
    : > "$RUNLOG"
    local detach=""
    command -v setsid >/dev/null 2>&1 && detach="setsid"
    # The server keeps running in this proot after the command returns (the wake lock keeps Termux awake).
    $detach nohup proot-distro login "$DISTRO" "${BINDS[@]}" -- /usr/local/bin/xifo-run --bg >"$RUNLOG" 2>&1 </dev/null &
    local _
    for _ in $(seq 1 150); do
        if grep -q '^XIFO_STARTED' "$RUNLOG"; then
            grep '^XIFO_STARTED' "$RUNLOG" | head -n 1
            return 0
        fi
        if grep -q '^XIFO_FAILED' "$RUNLOG"; then
            grep '^XIFO_FAILED' "$RUNLOG" | head -n 1
            tail -n 15 "$RUNLOG" | grep -v '^XIFO_'
            termux-wake-unlock 2>/dev/null || true
            return 1
        fi
        sleep 1
    done
    echo "XIFO_STARTED still loading after 150 seconds; check the logs"
}

stop_server() {
    proot-distro login "$DISTRO" -- /usr/local/bin/xifo-halt
    termux-wake-unlock 2>/dev/null || true
}

UPDLOG="$STAGE/update.log"
UPDPID="$STAGE/update.pid"

update_running() {
    local pid
    pid=$(cat "$UPDPID" 2>/dev/null)
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && ! grep -qE '^XIFO_UPDATE_(DONE|FAILED)' "$UPDLOG" 2>/dev/null
}

start_update() {
    if update_running; then
        echo "XIFO_UPDATE_ALREADY"
        return 0
    fi
    : > "$UPDLOG"
    local detach=""
    command -v setsid >/dev/null 2>&1 && detach="setsid"
    $detach nohup "$0" _update-worker >"$UPDLOG" 2>&1 </dev/null &
    echo $! > "$UPDPID"
    echo "XIFO_UPDATE_STARTED"
}

update_worker() {
    # the update itself (in the background for the app, in the window for xifo-update)
    termux-wake-lock 2>/dev/null || true
    proot-distro login "$DISTRO" "${BINDS[@]}" -- /usr/local/bin/xifo-update-run
    # (when the server was started again, this returns only once it stops; xifo-ctl stop lets go of the wake lock)
    termux-wake-unlock 2>/dev/null || true
}

update_status() {
    # first line: RUNNING, DONE <version>, FAILED <why> or IDLE; then the end of the update's log
    if [ ! -s "$UPDLOG" ]; then
        if update_running; then echo "RUNNING Starting"; else echo "IDLE"; fi
        return 0
    fi
    local done_line fail_line
    done_line=$(grep -m 1 '^XIFO_UPDATE_DONE' "$UPDLOG")
    fail_line=$(grep -m 1 '^XIFO_UPDATE_FAILED' "$UPDLOG")
    if [ -n "$fail_line" ]; then
        echo "FAILED ${fail_line#XIFO_UPDATE_FAILED }"
    elif [ -n "$done_line" ]; then
        echo "DONE ${done_line#XIFO_UPDATE_DONE }"
    elif update_running; then
        echo "RUNNING $(grep '^XIFO_UPDATE_STEP' "$UPDLOG" | tail -n 1 | sed 's/^XIFO_UPDATE_STEP //')"
    else
        echo "FAILED the update stopped before it finished"
    fi
    sed -E 's/\x1b\[[0-9;]*[A-Za-z]//g' "$UPDLOG" | grep -v '^XIFO_UPDATE_' | tail -n "${1:-30}"
}

EXTRA=()

import_file() {
    # import <path under Download>: a backup or a database from the PC
    local rel="${1:-}"
    case "$rel" in
        ""|/*|*..*) echo "XX  Pick a file in Download."; return 1 ;;
    esac
    if [ ! -f "$DL/$rel" ]; then
        echo "XX  $rel isn't in Download any more."
        return 1
    fi
    xifo-import "$DL/$rel" ${2:+"$2"}
}

case "${1:-status}" in
    start)   start_server ;;
    stop)    stop_server ;;
    update)  start_update ;;
    update-status) update_status "${2:-30}" ;;
    _update-worker) update_worker ;;
    update-check)
        update_running && echo "XIFO_UPDATING"
        out=$(inner update-check)
        echo "$out"
        if [ "${2:-}" = --auto ] && ! update_running && printf '%s' "$out" | grep -q '"autoStart": true'; then
            start_update >/dev/null
            echo "XIFO_AUTO_UPDATE_STARTED"
        fi
        ;;
    status)
        update_running && echo "XIFO_UPDATING"
        inner status
        ;;
    restart) stop_server; start_server ;;
    foreground)
        # xifo-start: the server in this Termux window, with its live log
        shift
        proot-distro login "$DISTRO" "${BINDS[@]}" -- /usr/local/bin/xifo-run "$@"
        ;;
    backup)
        if [ ${#BINDS[@]} -eq 0 ]; then
            echo "XIFO_BACKUP_FAILED Termux can't reach Download. Run termux-setup-storage in Termux and allow it."
            exit 1
        fi
        proot-distro login "$DISTRO" "${BINDS[@]}" -- /usr/local/bin/xifo-backup manual
        ;;
    import-list)
        if [ ! -d "$DL" ]; then
            echo '{"ok":true,"storage":false,"items":[]}'
            exit 0
        fi
        EXTRA=(--bind "$(realpath "$DL"):/mnt/xifo-dl")
        inner import-list
        ;;
    coop)
        # the open world (xifo_coop.py); banner pictures come from Download
        shift
        case "${1:-}" in
            banner-list|banner-set)
                if [ ! -d "$DL" ]; then
                    [ "$1" = banner-list ] && echo '{"ok":true,"storage":false,"items":[]}' && exit 0
                    echo '{"ok":false,"error":"Termux can'"'"'t reach Download. Run termux-setup-storage in Termux and allow it."}'
                    exit 1
                fi
                EXTRA=(--bind "$(realpath "$DL"):/mnt/xifo-dl")
                ;;
        esac
        inner coop "$@"
        ;;
    import)
        # import <file in Download> [characters]: "characters" also brings a PC world's players
        import_file "${2:-}" "${3:-}"
        ;;
    log)
        if [ "${2:-}" = run ]; then
            if [ -f "$RUNLOG" ]; then tail -n "${3:-120}" "$RUNLOG"; else echo "(no start log yet)"; fi
        elif [ "${2:-}" = all ]; then
            # (2026-12-23) every log at once: the start log here, then each server log inside Ubuntu
            echo "===== Last start"
            if [ -f "$RUNLOG" ]; then tail -n "${3:-120}" "$RUNLOG"; else echo "(no start log yet)"; fi
            inner log all "${3:-120}"
        else
            inner "$@"
        fi
        ;;
    folder)
        # folder [get|set <path inside phone storage>]: where the character saves go
        case "${2:-get}" in
            get)
                echo "{\"ok\":true,\"folder\":\"$CHARS_REL\",\"storage\":$([ -d "$SHARED" ] && echo true || echo false)}"
                ;;
            list)
                # folder list [path]: the folders inside a folder of phone storage, for the app's folder picker
                rel="${3:-}"
                if [ ! -d "$SHARED" ]; then
                    echo '{"ok":false,"error":"Termux can'"'"'t reach your phone storage. Run termux-setup-storage in Termux and allow it."}'
                    exit 1
                fi
                if [ -n "$rel" ]; then
                    case "$rel" in
                        /*|*..*|*[!A-Za-z0-9_./\ -]*)
                            echo '{"ok":false,"error":"That folder can'"'"'t be opened."}'
                            exit 1 ;;
                    esac
                fi
                dir="$SHARED${rel:+/$rel}"
                if [ ! -d "$dir" ]; then
                    echo '{"ok":false,"error":"That folder is not there any more."}'
                    exit 1
                fi
                printf '{"ok":true,"path":"%s","dirs":[' "$rel"
                first=1
                for d in "$dir"/*/; do
                    [ -d "$d" ] || continue
                    n=$(basename "$d")
                    case "$n" in *\"*|*\\*) continue ;; esac
                    [ $first = 1 ] || printf ','
                    printf '"%s"' "$n"
                    first=0
                done
                echo ']}'
                ;;
            set)
                rel="${3:-}"
                if [ ! -d "$SHARED" ]; then
                    echo '{"ok":false,"error":"Termux can'"'"'t reach your phone storage. Run termux-setup-storage in Termux and allow it."}'
                    exit 1
                fi
                case "$rel" in
                    ""|/*|*..*|*[!A-Za-z0-9_./\ -]*)
                        echo '{"ok":false,"error":"Pick a folder inside your phone storage, such as Download/XIFO-Characters."}'
                        exit 1 ;;
                esac
                if ! mkdir -p "$SHARED/$rel" 2>/dev/null; then
                    echo '{"ok":false,"error":"Could not create that folder."}'
                    exit 1
                fi
                printf '%s\n' "$rel" > "$STAGE/char-folder"
                echo "{\"ok\":true,\"folder\":\"$rel\",\"message\":\"Character saves will go to $rel. Auto-save uses it from the next server start.\"}"
                ;;
            *) echo '{"ok":false,"error":"Unknown folder command."}'; exit 1 ;;
        esac
        ;;
    char)
        # the character saves: list, json, select, save, load (the folder must be reachable)
        if [ "$CHARS_BOUND" != 1 ]; then
            echo '{"ok":false,"error":"Termux can'"'"'t reach your phone storage. Run termux-setup-storage in Termux and allow it."}'
            exit 1
        fi
        inner "$@"
        ;;
    *) inner "$@" ;;
esac
EOF

    chmod 755 "$bin/xifo-start" "$bin/xifo-stop" "$bin/xifo-update" "$bin/xifo-shell" "$bin/xifo-ctl" "$bin/xifo-import"
}

# Let the XIFO Server app send commands to Termux.
allow_external_apps() {
    local props="$HOME/.termux/termux.properties"
    mkdir -p "$HOME/.termux"
    touch "$props"
    if grep -qE '^[[:space:]]*#?[[:space:]]*allow-external-apps' "$props"; then
        sed -i -E 's/^[[:space:]]*#?[[:space:]]*allow-external-apps.*/allow-external-apps = true/' "$props"
    else
        printf '\nallow-external-apps = true\n' >> "$props"
    fi
    termux-reload-settings 2>/dev/null || true
}

# -----------------------------------------------------------------------------
#  Part 2: runs inside Ubuntu
# -----------------------------------------------------------------------------

# Shared by the setup and the start/stop helpers.
write_common() {
    mkdir -p "$LIB_DIR"
    cat > "$LIB_DIR/common.sh" <<'EOF'
# Shared settings for the XI: Forever Offline phone helpers.
XIFO_SRV=/root/xi-forever-offline-server
XIFO_VENV=/root/xifo-venv
XIFO_PASS_FILE=/root/.xifo-db-pass
XIFO_LOGS=/root/xifo-logs
XIFO_LIB=/usr/local/lib/xifo
XIFO_IP_FILE=/root/.xifo-ip     # a fixed server address set in the app (none: found each start)
XIFO_BACKUP_HOURS_FILE=/root/.xifo-backup-hours   # automatic backups: 0 (off), 2, 4, 6, 12 or 24
XIFO_LAST_BACKUP_FILE=/root/.xifo-last-backup     # when the last backup was made (seconds)
XIFO_BACKUP_MNT=/mnt/xifo-backups                 # Download/XIFO-Backups on the phone, bound in by Termux
XIFO_AUTO_UPDATE_FILE=/root/.xifo-auto-update     # "on": install updates by themselves while the server is stopped
XIFO_REPO_API=https://api.github.com/repos/Hurami89/xi-forever-offline-server

# The auction house stocking (the launcher's ah_sim, phone copy): "off", "stock" (lists items) or "stock-buy" (also buys
# the player's listings at fair prices). The app's Rules tab sets it in /root/xifo-state/ah-mode (default off).
AH_DIR="$XIFO_LIB/ah"
ah_mode() {
    local m
    m=$(cat /root/xifo-state/ah-mode 2>/dev/null)
    case "$m" in stock|stock-buy) echo "$m" ;; *) echo off ;; esac
}
ah_running() { pgrep -f "$AH_DIR/xifo_ah_sim.py" >/dev/null 2>&1; }
ah_stop() {
    local apid
    apid=$(awk '{print $1}' /root/xifo-state/ah.pid 2>/dev/null)
    [ -n "$apid" ] && kill "$apid" 2>/dev/null
    pkill -f "$AH_DIR/xifo_ah_sim.py" 2>/dev/null
    rm -f /root/xifo-state/ah.pid
}
ah_config() {
    mkdir -p "$AH_DIR"
    "$XIFO_VENV/bin/python" -c 'import json,sys; pw=open(sys.argv[1]).read().strip(); json.dump({"db_host":"127.0.0.1","db_port":3306,"db_user":"xi","db_pass":pw,"db_name":"xidb"}, open(sys.argv[2],"w"))' "$XIFO_PASS_FILE" "$AH_DIR/config.json"
    chmod 600 "$AH_DIR/config.json"
}
# Starts or stops the stocking so it matches the mode while the server runs (the server's supervisor calls this).
ah_sync() {
    local want apid amode started now extra
    want=$(ah_mode)
    read -r apid amode started 2>/dev/null < /root/xifo-state/ah.pid || true
    if [ "$want" = off ] || ! pgrep -x xi_map >/dev/null; then
        ah_stop
        return 0
    fi
    if [ -n "$apid" ] && [ "$amode" = "$want" ] && kill -0 "$apid" 2>/dev/null; then
        return 0
    fi
    now=$(date +%s)
    # a run that stopped on its own waits two minutes before it is started again
    if [ "$amode" = "$want" ] && [ -n "$started" ] && [ $((now - started)) -lt 120 ]; then
        return 0
    fi
    ah_stop
    ah_config
    ln -sf /root/xifo-state/rates.json "$AH_DIR/rates.json"
    extra=""
    [ "$want" = stock ] && extra="--stock-only"
    (cd "$AH_DIR" && exec "$XIFO_VENV/bin/python" -I "$AH_DIR/xifo_ah_sim.py" run $extra) >> "$XIFO_LOGS/ah.log" 2>&1 </dev/null &
    echo "$! $want $now" > /root/xifo-state/ah.pid
}
ah_json() {
    local running=false
    ah_running && running=true
    echo "{\"ok\":true,\"mode\":\"$(ah_mode)\",\"running\":$running}"
}

db_running() { mariadb-admin ping >/dev/null 2>&1; }

db_wait() {
    local i
    for i in $(seq 1 90); do
        db_running && return 0
        sleep 1
    done
    echo "MariaDB did not start. Its log is $XIFO_LOGS/mariadb.log" >&2
    return 1
}

# MariaDB runs as root here: under proot every user is really the Termux app,
# so a separate mysql user buys nothing and only causes permission trouble.
db_start() {
    db_running && return 0
    mkdir -p /run/mysqld "$XIFO_LOGS"
    # (9>&-: the database must not hold on to db_lock's lock for as long as it runs)
    setsid nohup /usr/sbin/mariadbd --user=root "$@" \
        >>"$XIFO_LOGS/mariadb.log" 2>&1 </dev/null 9>&- &
    db_wait
}

# One database user at a time while the server is off. proot-distro ends whatever a command started in its Ubuntu
# session when that command returns, the database too: two app commands at once (the Players page asks for accounts
# and characters together) would each start it, and the first to finish would stop it under the other. Held until
# the command ends (or db_unlock).
db_lock() {
    exec 9>/root/.xifo-db.lock
    flock -w 900 9 || true
}
db_unlock() { exec 9>&-; }

db_stop() {
    pkill -TERM -x mariadbd 2>/dev/null || return 0
    local i
    for i in $(seq 1 60); do
        pgrep -x mariadbd >/dev/null || return 0
        sleep 1
    done
    pkill -KILL -x mariadbd 2>/dev/null || true
}

# The server's own database login (user xi), over TCP like the server uses.
# (--skip-ssl: on this phone's own address; newer clients try TLS by default)
xi_mysql() { mariadb --skip-ssl -h127.0.0.1 -uxi -p"$(cat "$XIFO_PASS_FILE")" "$@"; }

# Best guess at the phone's Wi-Fi address. Newer Android versions can block
# these lookups; then pass the address to xifo-start yourself.
detect_ip() {
    local addr=""
    addr=$(ip -4 -o addr show 2>/dev/null \
        | awk '$2 ~ /^(wlan|swlan|ap|eth)/ { split($4, a, "/"); print a[1]; exit }')
    if [ -z "$addr" ]; then
        addr=$(ifconfig 2>/dev/null \
            | awk '/^wlan/ { f = 1 } f && /inet / { sub("addr:", "", $2); print $2; exit }')
    fi
    if [ -z "$addr" ]; then
        addr=$(hostname -I 2>/dev/null | tr ' ' '\n' \
            | grep -E '^(192\.168\.|10\.|172\.(1[6-9]|2[0-9]|3[01])\.)' | head -n 1)
    fi
    printf '%s' "$addr"
}

# Every IPv4 address this phone has (Wi-Fi, mobile data, VPNs).
all_ips() {
    {
        ip -4 -o addr show 2>/dev/null | awk '{ split($4, a, "/"); print a[1] }'
        ifconfig 2>/dev/null | awk '/inet / { sub("addr:", "", $2); print $2 }'
        hostname -I 2>/dev/null | tr ' ' '\n'
    } | grep -E '^[0-9]+(\.[0-9]+){3}$' | grep -v '^127\.' | sort -u
}

# The phone's Tailscale address (100.64.0.0/10), when the Tailscale app is connected.
detect_tailscale() {
    all_ips | grep -E '^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.' | head -n 1
}

# The phone's own IPv6 address on its network (Players connect over: IPv6): a global one that stays (not the
# "temporary" ones Android changes every day), Wi-Fi first. Visitors reach the world here through its IPv6 bridge.
XIFO_GAME_V6=127.88.66.1         # the zone address of an IPv6 world: each visitor's own bridge (launcher_bridge6.py)
detect_ipv6() {
    {
        ip -6 -o addr show scope global 2>/dev/null \
            | grep -v -E 'temporary|deprecated|tentative|dadfailed' \
            | awk '{ split($4, a, "/"); print ($2 ~ /^wlan/ ? 0 : 1), a[1] }'
        python3 - 2>/dev/null <<'PYV6'
import ipaddress, socket
try:
    for line in open("/proc/net/if_inet6"):
        hexa, _i, _plen, scope, flags, name = line.split()
        if scope == "00" and not int(flags, 16) & 0x69:      # global; not temporary, dad failed, deprecated, tentative
            print(0 if name.startswith("wlan") else 1, ipaddress.IPv6Address(bytes.fromhex(hexa)))
except OSError:
    pass
try:                                                          # last: the address the phone itself goes out from
    probe = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    probe.connect(("2001:4860:4860::8888", 53))
    print(2, probe.getsockname()[0])
except OSError:
    pass
PYV6
    } | awk '$2 !~ /^f[cdeC-E]/ && $2 ~ /:/' | sort -s -k1,1n | awk '{ print $2; exit }'
}

# The internet's view of this network (for players outside it; needs router port forwarding).
XIFO_PUBLIC_CACHE=/root/.xifo-public-ip
detect_public() {
    local a
    a=$(curl -fsS --max-time 8 https://api.ipify.org 2>/dev/null || curl -fsS --max-time 8 https://ifconfig.me/ip 2>/dev/null)
    if [[ "$a" =~ ^[0-9]+(\.[0-9]+){3}$ ]]; then
        echo "$a" > "$XIFO_PUBLIC_CACHE"
        printf '%s' "$a"
    fi
}

# What the server address setting says: auto (Wi-Fi), tailscale, public, or a fixed address.
address_mode() {
    local m
    m=$(head -n 1 "$XIFO_IP_FILE" 2>/dev/null | tr -d '[:space:]')
    case "$m" in
        ""|auto) echo auto ;;
        tailscale|public|ipv6) echo "$m" ;;
        relay:*) echo relay ;;
        *) echo fixed ;;
    esac
}

# The address to give players, for the current setting. $1 = "cached" uses the last public address
# instead of asking the internet (for status refreshes).
resolve_address() {
    case "$(address_mode)" in
        auto)      detect_ip ;;
        tailscale) detect_tailscale ;;
        public)
            if [ "${1:-}" = cached ] && [ -s "$XIFO_PUBLIC_CACHE" ]; then
                head -n 1 "$XIFO_PUBLIC_CACHE" | tr -d '[:space:]'
            else
                detect_public
            fi
            ;;
        fixed)     head -n 1 "$XIFO_IP_FILE" | tr -d '[:space:]' ;;
        relay)     head -n 1 "$XIFO_IP_FILE" | tr -d '[:space:]' | sed 's/^relay://' ;;
        ipv6)      detect_ipv6 ;;
    esac
}
EOF
}

install_packages() {
    export DEBIAN_FRONTEND=noninteractive

    # Package scripts can't start services under proot; tell them not to try.
    printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
    chmod 755 /usr/sbin/policy-rc.d

    # shellcheck disable=SC1091
    . /etc/os-release
    say "Installing build tools and MariaDB (Ubuntu ${VERSION_ID:-?}, $(uname -m))"
    apt-get update

    # The project builds with g++ 15 (C++23). Older Ubuntu releases don't have it.
    if ! apt-cache show g++-15 >/dev/null 2>&1; then
        die "This Ubuntu (${VERSION_ID:-unknown}) has no g++-15. In Termux run:
      pkg upgrade proot-distro && proot-distro reset $DISTRO
    then run this setup again."
    fi

    apt-get install -y --no-install-recommends \
        build-essential g++-15 cmake ninja-build pkg-config git ca-certificates \
        python3 python3-dev python3-venv python3-pip \
        libluajit-5.1-dev libzmq3-dev libssl-dev zlib1g-dev libzstd-dev \
        libdwarf-dev binutils-dev libmariadb-dev-compat \
        mariadb-server mariadb-client \
        iproute2 net-tools procps hostname luajit curl

    # Newer MariaDB packages keep the old mysql* command names in a separate
    # package. dbtool calls mysql and mysqldump, so make sure they exist.
    if apt-cache show mariadb-client-compat >/dev/null 2>&1; then
        apt-get install -y --no-install-recommends mariadb-client-compat || true
    fi
    command -v mysql     >/dev/null || ln -sf "$(command -v mariadb)"      /usr/local/bin/mysql
    command -v mysqldump >/dev/null || ln -sf "$(command -v mariadb-dump)" /usr/local/bin/mysqldump
}

setup_mariadb() {
    say "Setting up the database server"

    cat > /etc/mysql/mariadb.conf.d/99-xifo-phone.cnf <<'EOF'
[mysqld]
# proot on Android has no native async I/O
innodb_use_native_aio   = 0
# only the server on this phone talks to the database
bind-address            = 127.0.0.1
innodb_buffer_pool_size = 256M
EOF

    if [ ! -d /var/lib/mysql/mysql ]; then
        mariadb-install-db --user=root --datadir=/var/lib/mysql >/dev/null
    fi

    db_start

    if [ ! -s "$XIFO_PASS_FILE" ]; then
        head -c 64 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c1-24 > "$XIFO_PASS_FILE"
        chmod 600 "$XIFO_PASS_FILE"
    fi
    local pw sql
    pw=$(cat "$XIFO_PASS_FILE")
    sql="CREATE USER IF NOT EXISTS 'xi'@'localhost' IDENTIFIED BY '$pw';
         CREATE USER IF NOT EXISTS 'xi'@'127.0.0.1' IDENTIFIED BY '$pw';
         ALTER USER 'xi'@'localhost' IDENTIFIED BY '$pw';
         ALTER USER 'xi'@'127.0.0.1' IDENTIFIED BY '$pw';
         GRANT ALL PRIVILEGES ON xidb.* TO 'xi'@'localhost';
         GRANT ALL PRIVILEGES ON xidb.* TO 'xi'@'127.0.0.1';
         FLUSH PRIVILEGES;"

    if xi_mysql -e 'SELECT 1' >/dev/null 2>&1; then
        :   # login already works from an earlier run
    elif mariadb -uroot -e 'SELECT 1' >/dev/null 2>&1; then
        mariadb -uroot -e "$sql"
    else
        # MariaDB's root login checks which Linux user is connecting. Under
        # proot that check can see the Termux app's real user instead of root
        # and refuse. One maintenance start without login checks fixes it.
        warn "Root login refused (normal under proot). Creating the server's login in maintenance mode."
        db_stop
        db_start --skip-grant-tables --skip-networking
        mariadb -e "FLUSH PRIVILEGES; $sql"
        db_stop
        db_start
    fi

    xi_mysql -e 'SELECT 1' >/dev/null || die "The server's database login (xi) doesn't work."
}

get_source() {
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
    say "Downloading navigation meshes (large)"
    git -C "$XIFO_SRV" submodule update --init --recursive --depth 1 navmeshes ximeshes
}

# The launcher's rule code from the client repo (only these files), so the phone's Rules tab and its defaults
# are the PC launcher's own. Fetched again at every update; the phone's rules stay in /root/xifo-state.
get_launcher_kit() {
    say "Downloading the launcher's rule and hosting files"
    local new=/root/xifo-kit.new
    rm -rf "$new"
    if git clone --quiet --depth 1 --filter=blob:none --sparse "$CLIENT_URL" "$new" \
        && git -C "$new" sparse-checkout set --no-cone "${KIT_FILES[@]}" \
        && [ -f "$new/launcher_core.py" ] && [ -f "$new/launcher_settings.py" ] && [ -f "$new/launcher_coop.py" ]; then
        rm -rf /root/xifo-kit
        mv "$new" /root/xifo-kit
    else
        rm -rf "$new"
        if [ -f /root/xifo-kit/launcher_core.py ]; then
            warn "Couldn't download the launcher's rule files; keeping the ones from last time."
        else
            warn "Couldn't download the launcher's rule files. The Rules tab needs them: run the update again later."
        fi
    fi
}

setup_python() {
    say "Installing dbtool's Python packages"
    [ -x "$XIFO_VENV/bin/python" ] || python3 -m venv "$XIFO_VENV"
    # shellcheck disable=SC1091
    . "$XIFO_VENV/bin/activate"
    pip install --quiet --upgrade pip wheel
    pip install --quiet -r "$XIFO_SRV/tools/requirements.txt"
    # the open world's banner: the launcher's own code shrinks the picture with Pillow
    pip install --quiet pillow || warn "Pillow didn't install: a banner for your open world can't be set until it does."
}

write_settings() {
    local f="$XIFO_SRV/settings/network.lua" pw
    pw=$(cat "$XIFO_PASS_FILE")
    [ -f "$f" ] || cp "$XIFO_SRV/settings/default/network.lua" "$f"
    sed -i -E \
        -e "s/^([[:space:]]*SQL_LOGIN[[:space:]]*=[[:space:]]*)'[^']*'/\1'xi'/" \
        -e "s/^([[:space:]]*SQL_PASSWORD[[:space:]]*=[[:space:]]*)'[^']*'/\1'$pw'/" \
        "$f"
    grep -q "SQL_PASSWORD *= *'$pw'" "$f" || die "Couldn't write the database login into $f"
}

build_server() {
    # A big C++ file can take 3-4 GB of RAM to compile, so run fewer jobs at
    # once than the phone has cores. Set XIFO_JOBS=1 if the build gets killed.
    local mem_gb jobs cores
    mem_gb=$(awk '/^MemTotal/ { print int($2 / 1048576) }' /proc/meminfo)
    cores=$(nproc)
    jobs=$(( mem_gb / 4 ))
    [ "$jobs" -ge 1 ] || jobs=1
    [ "$jobs" -le "$cores" ] || jobs=$cores
    jobs=${XIFO_JOBS:-$jobs}

    say "Building the server with $jobs job(s) (${mem_gb} GB RAM). This can take a few hours."
    cd "$XIFO_SRV"
    export CC=gcc-15 CXX=g++-15
    # LTO off: linking xi_map with LTO needs more memory than most phones have.
    cmake --preset default -DENABLE_IPO=OFF -DWARNINGS_AS_ERRORS=OFF
    cmake --build --preset release -j "$jobs" --target "${SERVER_BINS[@]}"

    local b
    for b in "${SERVER_BINS[@]}"; do
        [ -x "$XIFO_SRV/$b" ] || die "Build finished but $b is missing."
    done
}

setup_database() {
    cd "$XIFO_SRV"
    if [ "$(xi_mysql -N -e "SHOW DATABASES LIKE 'xidb';")" = xidb ]; then
        say "Updating the game database"
        python tools/dbtool.py update
    else
        say "Creating the game database (a few minutes)"
        python tools/dbtool.py setup xidb
    fi
}

install_ubuntu_helpers() {
    cat > /usr/local/bin/xifo-run <<'EOF'
#!/usr/bin/env bash
# Start the XI: Forever Offline server. CTRL+C stops it.
#   xifo-run [ADDRESS]        in a Termux window, with the live map log
#   xifo-run --bg [ADDRESS]   for the XIFO Server app: start and return (prints XIFO_STARTED or XIFO_FAILED)
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh

bg=0
if [ "${1:-}" = "--bg" ]; then
    bg=1
    shift
fi

# The address: given here, else the one fixed in the app, else found now.
addr="${1:-}"
[ -n "$addr" ] || addr=$(resolve_address)
if [ -z "$addr" ]; then
    case "$(address_mode)" in
        tailscale) why="Tailscale isn't connected on this phone. Open the Tailscale app and connect, or pick another address in the app." ;;
        relay)     why="The relay address is missing. Pick A relay server again in the app." ;;
        ipv6)      why="This phone has no IPv6 address on its network right now (is it on Wi-Fi, and does the router hand out IPv6?). Pick another address in the app, or try again." ;;
        public)    why="Couldn't reach the internet to look up your public address." ;;
        *)         why="Couldn't find the phone's Wi-Fi address. Set a fixed one in the app, or run: xifo-start 192.168.x.x" ;;
    esac
    echo "$why"
    [ "$bg" = 1 ] && echo "XIFO_FAILED $why"
    exit 1
fi

if pgrep -x xi_map >/dev/null; then
    if [ "$bg" = 1 ]; then
        echo "XIFO_STARTED $addr (it was already running)"
        exit 0
    fi
    echo "The server is already running. Run xifo-stop first."
    exit 1
fi

db_lock                      # (a command that started the database for itself stops it first)
if ! db_start; then
    [ "$bg" = 1 ] && echo "XIFO_FAILED the database did not start (see the db log)"
    exit 1
fi
db_unlock
zone_addr="$addr"
[ "$(address_mode)" = ipv6 ] && zone_addr="$XIFO_GAME_V6"   # over IPv6 the game finds the world at its own bridge
if ! xi_mysql xidb -e "UPDATE zone_settings SET zoneip = '$zone_addr';"; then
    [ "$bg" = 1 ] && echo "XIFO_FAILED could not set the server address in the database"
    exit 1
fi

cd "$XIFO_SRV" || exit 1
if [ "$(address_mode)" = relay ] && [ -z "$(detect_tailscale)" ]; then
    echo "Warning: Tailscale isn't connected on this phone, so players coming through the relay ($addr) can't reach it."
fi
# the open world (Server tab, Open world): its address and the server's co-op settings, before the servers start
"$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" prepare "$addr" >> "$XIFO_LOGS/coop.log" 2>&1 || true
[ "$(address_mode)" = ipv6 ] && echo "$addr" > /root/xifo-state/ipv6-address
# the server programs are built by the setup script; without them nothing can start
missing=""
for s in xi_connect xi_search xi_world xi_map; do
    [ -x "./$s" ] || missing="$missing $s"
done
if [ -n "$missing" ]; then
    why="the server isn't built (missing:$missing). Run xifo-phone-setup.sh again in Termux and let it finish (it ends with \"Server installed\")."
    echo "$why"
    [ "$bg" = 1 ] && echo "XIFO_FAILED $why"
    exit 1
fi
# the rules (Rules tab), written into the server's files with the launcher's code, as the PC launcher does at PLAY
mkdir -p "$XIFO_LOGS"
python3 -I "$XIFO_LIB/xifo_rules.py" start > "$XIFO_LOGS/rules.log" 2>&1 \
    || echo "$(date '+%F %T') the rules were not written; the server starts with the files it has" >> "$XIFO_LOGS/rules.log"
# phone defaults: no AI chatter unless chosen in the app (the phone has no AI helper; bots would wait 25 s per reply)
luajit "$XIFO_LIB/xifoctl.lua" "$XIFO_SRV" phone-defaults >/dev/null 2>&1
# the phone's own server module (server message in chat at login); the server loads modules/custom/late at start
if [ -d modules/custom/late ]; then
    cp "$XIFO_LIB/xifo_server_message.lua" modules/custom/late/xifo_server_message.lua 2>/dev/null
    cp "$XIFO_LIB/xifo_gm_queue.lua" modules/custom/late/xifo_gm_queue.lua 2>/dev/null     # (the app's GM page)
fi
mkdir -p /root/xifo-state/gm
rm -f /root/xifo-state/gm/queue.txt /root/xifo-state/gm/queue.work      # (nothing left over from before runs at start)
# alliance_record.lua makes its folder with a Windows-only command, so make it here.
mkdir -p log/alliance-record
for s in xi_connect xi_search xi_profile xi_world; do
    setsid nohup "./$s" --log "log/${s#xi_}-server.log" >/dev/null 2>&1 </dev/null &
done
sleep 2
date +%s > /root/xifo-state/started-at      # (the Performance card's "up for")
ports=$(xi_mysql xidb -N -e "SELECT DISTINCT zoneport FROM zone_settings WHERE zoneport <> 0 ORDER BY zoneport;")
for p in $ports; do
    setsid nohup ./xi_map --log "log/map-server-$p.log" --ip "$zone_addr" --port "$p" \
        >/dev/null 2>&1 </dev/null &
done

# still running a few seconds later? (a program that stops at once leaves its reason at the end of its log)
sleep 5
dead=""
for s in xi_connect xi_world xi_map; do
    pgrep -x "$s" >/dev/null || dead="$dead $s"
done
if [ -n "$dead" ]; then
    first=${dead# }
    first=${first%% *}
    case "$first" in
        xi_map) log=$(ls -t log/map-server-*.log 2>/dev/null | head -n 1) ;;
        *)      log="log/${first#xi_}-server.log" ;;
    esac
    last=""
    [ -n "$log" ] && [ -f "$log" ] && last=$(grep -v '^\s*$' "$log" | tail -n 3 | tr '\n' ' ' | cut -c1-400)
    for s in xi_connect xi_search xi_profile xi_world xi_map; do pkill -x "$s" 2>/dev/null; done
    why="it stopped right away:$dead. ${last:+Its log ends: $last}(Logs tab for more)"
    echo "$why"
    [ "$bg" = 1 ] && echo "XIFO_FAILED $why"
    exit 1
fi

# the open world's service, when hosting is on (or visitors are still to go home)
"$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" start >> "$XIFO_LOGS/coop.log" 2>&1 || true

# automatic backups while the server runs (the timer stops by itself with the server)
pkill -f /usr/local/bin/xifo-backup-loop 2>/dev/null
setsid nohup /usr/local/bin/xifo-backup-loop >>"$XIFO_LOGS/backup.log" 2>&1 </dev/null &

# While the server runs: the open world's service is started when hosting is switched on (or it stopped).
bridge6_pid=/root/xifo-state/bridge6.pid
bridge6_start() {
    local door pid
    pid=$(cat "$bridge6_pid" 2>/dev/null)
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        return 0
    fi
    door=$(grep -oE '"port": *[0-9]+' /root/xifo-state/coop.json 2>/dev/null | grep -oE '[0-9]+$')
    python3 -I "$XIFO_LIB/launcher_bridge6.py" world --door "${door:-54100}" >> "$XIFO_LOGS/bridge6.log" 2>&1 &
    echo $! > "$bridge6_pid"
}
bridge6_stop() {
    local pid
    pid=$(cat "$bridge6_pid" 2>/dev/null)
    [ -n "$pid" ] && kill "$pid" 2>/dev/null
    rm -f "$bridge6_pid"
}
supervise() {
    local pid now6 was6 n=0
    was6=$(cat /root/xifo-state/ipv6-address 2>/dev/null)
    while pgrep -x 'xi_(map|world|connect)' >/dev/null; do
        if [ "$(address_mode)" = ipv6 ]; then
            bridge6_start
            # (Starlink and other internet can hand out a new IPv6 network now and then: the world follows it)
            if [ $((n % 4)) = 0 ]; then
                now6=$(detect_ipv6)
                if [ -n "$now6" ] && [ "$now6" != "$was6" ]; then
                    echo "$(date '+%F %T') This phone's IPv6 address is now $now6 (was ${was6:-none})." >> "$XIFO_LOGS/bridge6.log"
                    "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" prepare "$now6" >> "$XIFO_LOGS/coop.log" 2>&1
                    echo "$now6" > /root/xifo-state/ipv6-address
                    was6="$now6"
                fi
            fi
        else
            bridge6_stop
        fi
        n=$((n + 1))
        pid=$(cat /root/xifo-state/coop/service.pid 2>/dev/null)
        if { [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; } \
            && grep -qE '"hosting": *true' /root/xifo-state/coop.json 2>/dev/null; then
            "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" start >> "$XIFO_LOGS/coop.log" 2>&1
        fi
        ah_sync
        sleep 15
    done
    bridge6_stop
    ah_stop
}

if [ "$bg" = 1 ]; then
    echo "XIFO_STARTED $addr"
    # Stay until the server stops: proot-distro ends every program of this Ubuntu session when the command it
    # was given returns, so returning here would take the server down with it. (xifo-halt or a crash ends this.)
    supervise
    exit 0
fi
supervise &

cat <<MSG

  XI: Forever Offline server starting on $addr
  On your PC, connect with:   xiloader --server $addr
  (or put $addr wherever your launcher or Ashita profile has 127.0.0.1)

  The map server takes a while to load zones the first time.
  Live map log below. CTRL+C stops the server.

MSG

sleep 1
tail -n 20 -F log/map-server-*.log &
tail_pid=$!
trap 'echo; kill $tail_pid 2>/dev/null; /usr/local/bin/xifo-halt; exit 0' INT TERM
wait "$tail_pid"
exit 0
EOF

    cat > /usr/local/bin/xifo-halt <<'EOF'
#!/usr/bin/env bash
# Stop the XI: Forever Offline server and its database.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh

echo "Stopping the server..."
"$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" stop >/dev/null 2>&1 || true
pkill -f "$XIFO_LIB/launcher_bridge6.py" 2>/dev/null
rm -f /root/xifo-state/bridge6.pid
for s in xi_map xi_world xi_profile xi_search xi_connect; do
    pkill -TERM -x "$s" 2>/dev/null
done
for _ in $(seq 1 30); do
    pgrep -x 'xi_(map|world|profile|search|connect)' >/dev/null || break
    sleep 1
done
pkill -KILL -x 'xi_(map|world|profile|search|connect)' 2>/dev/null
pkill -f 'tail -n 20 -F log/map-server' 2>/dev/null
pkill -f /usr/local/bin/xifo-backup-loop 2>/dev/null
"$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_autosave.py" tick-halt >>"$XIFO_LOGS/autosave.log" 2>&1 || true
ah_stop
db_stop
echo "Server stopped."
EOF

    cat > /usr/local/bin/xifo-import-inner <<'EOF'
#!/usr/bin/env bash
# Bring a world from the PC into this server. Takes any of:
#   xifo-world-*.zip from Export-XIFOWorld.ps1 (database + world files)
#   a database backup from the client or dbtool: .sql, .sql.gz, or a .zip with a .sql inside
# The phone's current database and world files are saved first, in /root/xifo-backups.
set -euo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh

src="${1:?usage: xifo-import-inner <backup file> [characters]}"
mode="${2:-}"          # characters: also bring a PC world's player accounts and characters
work=/root/xifo-import-tmp
stamp=$(date +%Y%m%d-%H%M%S)
backups=/root/xifo-backups
rm -rf "$work"
mkdir -p "$work" "$backups"

# What the file is, by its contents: a browser or a phone can save a download under another name (.json, .bin...)
kind=$(python3 - "$src" <<'PY'
import re, sys
with open(sys.argv[1], 'rb') as f:
    head = f.read(65536)
text = head.decode('utf-8', 'replace')
if head[:4] in (b'PK\x03\x04', b'PK\x05\x06'):
    print('zip')
elif head[:2] == b'\x1f\x8b':
    print('gz')
elif re.search(r'(?i)MariaDB dump|MySQL dump|CREATE TABLE|INSERT INTO', text):
    print('sql')
elif '<html' in text[:4000].lower() or '<!doctype' in text[:200].lower():
    print('html')
elif text.lstrip('\ufeff \r\n\t')[:1] in ('{', '['):
    print('json')
else:
    print('unknown')
PY
)
case "$kind:${src,,}" in
    zip:*.zip|gz:*.gz|sql:*.sql) ;;
    zip:*|gz:*|sql:*) echo "    $(basename "$src") is really a ${kind/gz/gzip} file; reading it as one." ;;
esac

sql=""
case "$kind" in
    zip)
        echo "==> Unpacking $(basename "$src")"
        # Windows zips can use \ between folders; never write outside the import folder.
        python3 - "$src" "$work" <<'PY'
import os, sys, zipfile
src, dest = sys.argv[1], os.path.realpath(sys.argv[2])
with zipfile.ZipFile(src) as z:
    for info in z.infolist():
        name = info.filename.replace('\\', '/').lstrip('/')
        if not name or name.endswith('/'):
            continue
        path = os.path.realpath(os.path.join(dest, name))
        if not path.startswith(dest + os.sep):
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with z.open(info) as fin, open(path, 'wb') as fout:
            while True:
                chunk = fin.read(1 << 20)
                if not chunk:
                    break
                fout.write(chunk)
PY
        # the export's xidb.sql, else the biggest .sql (or .sql.gz) anywhere in the zip
        if [ -s "$work/xidb.sql" ]; then
            sql="$work/xidb.sql"
        else
            gz=$(find "$work" -type f -iname '*.sql.gz' -printf '%s %p\n' | sort -rn | head -n 1 | cut -d' ' -f2-)
            [ -n "$gz" ] && gunzip -c "$gz" > "$work/from-zip.sql" && sql="$work/from-zip.sql"
            if [ -z "$sql" ]; then
                sql=$(find "$work" -type f -iname '*.sql' -printf '%s %p\n' | sort -rn | head -n 1 | cut -d' ' -f2-)
            fi
        fi
        ;;
    gz)
        echo "==> Unpacking $(basename "$src")"
        gunzip -c "$src" > "$work/xidb.sql"
        sql="$work/xidb.sql"
        ;;
    sql)
        sql="$src"
        ;;
    json)
        # say what it holds, so it can be told apart (a character file, a setting, a web answer...)
        what=$(python3 - "$src" <<'PY'
import json, os, sys
p = sys.argv[1]
try:
    with open(p, 'r', encoding='utf-8-sig', errors='replace') as f:
        d = json.load(f)
except Exception as e:
    print('JSON that could not be read (%s)' % type(e).__name__)
    sys.exit()
size = os.path.getsize(p)
if isinstance(d, dict):
    keys = list(d.keys())
    print('JSON, %d KB, with: %s%s' % (size // 1024, ', '.join(str(k) for k in keys[:15]), ' ...' if len(keys) > 15 else ''))
elif isinstance(d, list):
    print('a JSON list of %d entries, %d KB' % (len(d), size // 1024))
else:
    print('JSON, %d KB' % (size // 1024))
PY
)
        echo "XX  $(basename "$src") isn't a database backup: it's $what."
        echo "XX  A database backup is a .sql or .sql.gz (or a .zip with one inside). Paste this line to Claude if unsure."
        exit 1
        ;;
    html)
        echo "XX  $(basename "$src") is a web page, not a database backup (the link may have needed signing in, or it"
        echo "XX  pointed at a page instead of the file). Download the backup file itself again."
        exit 1
        ;;
    *)
        echo "XX  $(basename "$src") isn't a database backup: expected a .sql, .sql.gz or .zip inside."
        exit 1
        ;;
esac

if [ -z "$sql" ] || [ ! -s "$sql" ]; then
    echo "XX  No database backup (.sql) found in $(basename "$src")."
    exit 1
fi
if ! grep -qiE 'MariaDB dump|MySQL dump|CREATE TABLE|INSERT INTO' < <(head -c 20000 "$sql"); then
    echo "XX  $(basename "$sql") doesn't look like a database backup."
    exit 1
fi

# A full backup has the game's own tables too. A "player data only" backup (dbtool's protected tables)
# is loaded over the phone's database instead of replacing it.
full=0
grep -q 'CREATE TABLE `zone_settings`' "$sql" && full=1
squads=0
grep -q 'CREATE TABLE `squad_mate`' "$sql" && squads=1
echo "    $(basename "$sql"): $([ "$full" = 1 ] && echo "full backup" || echo "player data only")"

echo "==> Stopping the server"
/usr/local/bin/xifo-halt >/dev/null 2>&1 || true
db_start

echo "==> Saving the phone's current world to $backups"
pw=$(cat "$XIFO_PASS_FILE")
if [ "$(xi_mysql -N -e "SHOW DATABASES LIKE 'xidb';")" = xidb ]; then
    MYSQL_PWD="$pw" mariadb-dump --skip-ssl -h127.0.0.1 -uxi --hex-blob --single-transaction --routines --triggers xidb \
        | gzip > "$backups/phone-xidb-$stamp.sql.gz"
fi
tracked=$(git -C "$XIFO_SRV" ls-files modules/custom/lua settings)
(
    cd "$XIFO_SRV"
    find modules/custom/lua settings -maxdepth 1 -type f 2>/dev/null | sed 's|^\./||' \
        | grep -vxF -f <(printf '%s\n' "$tracked") \
        | tar -czf "$backups/phone-world-files-$stamp.tar.gz" -T - 2>/dev/null || true
)
[ -f /root/xifo-state/rates.json ] && cp /root/xifo-state/rates.json "$backups/phone-rates-$stamp.json"

echo "==> Loading the PC database (a few minutes)"
if [ "$full" = 1 ]; then
    xi_mysql -e "DROP DATABASE IF EXISTS xidb; CREATE DATABASE xidb CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;"
elif [ "$(xi_mysql -N -e "SHOW DATABASES LIKE 'xidb';")" != xidb ]; then
    echo "XX  This backup has player data only, and the phone has no game database to load it into."
    echo "    Run the setup script first (it creates the database), then import again."
    exit 1
fi
# Triggers in a dump name the PC's database user (DEFINER); here they belong to the server's own login.
sed -E 's/DEFINER=`[^`]*`@`[^`]*`//g' "$sql" | xi_mysql xidb

echo "==> Copying the world files"
copied=0
# server files from git stay as they are; the PC's own files (squad recruits, bot stories, rule sets,
# launcher options...) come over. PC-only files are left out.
skip='^(kit_paths\.lua|mods_state\.lua|bots_chat_(in|out)\.txt|bots_chat_state\.json|coop_in\.txt|.*\.tmp|.*\.bak|.*\.before-.*)$'
if [ -d "$work/world/modules/custom/lua" ]; then
    for f in "$work"/world/modules/custom/lua/*; do
        [ -f "$f" ] || continue
        name=$(basename "$f")
        rel="modules/custom/lua/$name"
        grep -qxF "$rel" <<< "$tracked" && continue
        [[ "$name" =~ $skip ]] && continue
        cp "$f" "$XIFO_SRV/$rel"
        copied=$((copied + 1))
    done
fi
if [ -d "$work/world/settings" ]; then
    for f in "$work"/world/settings/*.lua; do
        [ -f "$f" ] || continue
        name=$(basename "$f")
        # network.lua holds the PC's database login; the phone keeps its own
        [ "$name" = network.lua ] && continue
        cp "$f" "$XIFO_SRV/settings/$name"
        copied=$((copied + 1))
    done
    # what the launcher wrote last time (tells your own edits in those files from the launcher's)
    if [ -d "$work/world/settings/.launcher-base" ]; then
        mkdir -p "$XIFO_SRV/settings/.launcher-base"
        cp "$work"/world/settings/.launcher-base/*.lua "$XIFO_SRV/settings/.launcher-base/" 2>/dev/null || true
    fi
fi
echo "    $copied files"

echo "==> The rules (Rules tab)"
rates=$(find "$work" -type f -name rates.json -path '*launcher/*' | head -n 1)
if [ -n "$rates" ] && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$rates" 2>/dev/null; then
    mkdir -p /root/xifo-state
    cp "$rates" /root/xifo-state/rates.json
    echo "    the launcher's rules came with the backup"
    python3 -I "$XIFO_LIB/xifo_rules.py" start >/dev/null 2>&1 || echo "!!  The rules will be written at the next start."
elif [ -d "$work/world/settings" ]; then
    echo "    taken from the backup's settings files"
    python3 -I "$XIFO_LIB/xifo_rules.py" adopt >/dev/null 2>&1 || echo "!!  The rules will be taken at the next start."
else
    echo "    unchanged (the backup has no settings files)"
fi

# The open world's settings (who may visit, password, description, banner), when the backup has them. Hosting
# itself stays off after an import: switch it on in the app (Server tab, Open world) when you want visitors.
coopjson=$(find "$work" -type f -name coop.json -path '*launcher/*' | head -n 1)
if [ -n "$coopjson" ] && python3 -c 'import json,sys; assert isinstance(json.load(open(sys.argv[1])), dict)' "$coopjson" 2>/dev/null; then
    echo "==> The open world's settings"
    base=$(dirname "$coopjson")
    mkdir -p /root/xifo-state/coop
    python3 - "$coopjson" /root/xifo-state/coop.json <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding='utf-8'))
data['hosting'] = False                  # (switched on again in the app)
data['address'], data['zoneip_set'] = '', ''
with open(sys.argv[2], 'w', encoding='utf-8') as f:
    json.dump(data, f, indent=2)
PY
    [ -f "$base/hardcore.json" ] && cp "$base/hardcore.json" /root/xifo-state/hardcore.json
    [ -f "$base/coop/banner.png" ] && cp "$base/coop/banner.png" /root/xifo-state/coop/banner.png
    echo "    kept (hosting is off until you switch it on in the app)"
fi
# a PC world brings its launcher's AI chatter choice; the phone has no AI helper, so it starts off here
luajit "$XIFO_LIB/xifoctl.lua" "$XIFO_SRV" phone-defaults import >/dev/null 2>&1 || true

echo "==> Bringing the database up to this server's version"
cd "$XIFO_SRV"
# dbtool reads the login from settings/network.lua: make sure it is the phone's
net="$XIFO_SRV/settings/network.lua"
[ -f "$net" ] || cp "$XIFO_SRV/settings/default/network.lua" "$net"
sed -i -E \
    -e "s/^([[:space:]]*SQL_LOGIN[[:space:]]*=[[:space:]]*)'[^']*'/\1'xi'/" \
    -e "s/^([[:space:]]*SQL_PASSWORD[[:space:]]*=[[:space:]]*)'[^']*'/\1'$pw'/" \
    -e "s/^([[:space:]]*SQL_DATABASE[[:space:]]*=[[:space:]]*)'[^']*'/\1'xidb'/" \
    "$net"
# shellcheck disable=SC1091
. "$XIFO_VENV/bin/activate"
# dbtool can print an error and still exit 0, so read what it says too
if ! python tools/dbtool.py update 2>&1 | tee "$work/dbtool.log"; then
    echo "XX  The database update failed (see above). The PC database is loaded but may not match this server."
    exit 1
fi
if grep -qiE 'incorrect mysql|error|traceback' "$work/dbtool.log"; then
    echo "XX  The database update reported a problem (see above). The PC database is loaded but may not match this server."
    exit 1
fi

# A world from a PC comes without its players: their characters come over when they visit (Open world), the way the
# launcher brings them. One of the phone's own backups brings everything back.
phone_backup=0
case "$(basename "$src")" in
    xifo-auto-*|xifo-manual-*|xifo-preupdate-*) phone_backup=1 ;;
esac
[ -n "$(find "$work" -path '*launcher/phone-backup.txt' 2>/dev/null | head -n 1)" ] && phone_backup=1
left=0
if [ "$phone_backup" = 0 ] && [ "$mode" != characters ]; then
    echo "==> Leaving the PC's players behind (their characters come over when they visit)"
    if ! stripped=$("$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" strip-players 2>&1 | tail -n 1) \
            || ! printf '%s' "$stripped" | grep -q '"ok": true'; then
        echo "XX  The PC's players could not be left behind: $stripped"
        echo "XX  The world is loaded with them. Your phone's world from before is in /root/xifo-backups."
        exit 1
    fi
    left=$(printf '%s' "$stripped" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("characters", 0))')
    echo "    $left character(s) stayed on the PC"
fi

accounts=$(xi_mysql xidb -N -e "SELECT COUNT(*) FROM accounts WHERE id > 0 AND id < 21000000;" 2>/dev/null || echo "?")
chars=$(xi_mysql xidb -N -e "SELECT COUNT(*) FROM chars WHERE accid > 0 AND accid < 21000000;" 2>/dev/null || echo "?")
world=0
[ -d "$work/world" ] && world=1
db_stop
rm -rf "$work"
echo
echo "XIFO_IMPORTED accounts=$accounts characters=$chars left=$left"
if [ "$squads" = 0 ]; then
    echo "!!  This backup has no squad tables, so squad mates did not come over (a player-data-only backup"
    echo "    leaves them out). A full backup, or Export-XIFOWorld.ps1, brings them."
fi
if [ "$world" = 0 ]; then
    echo "!!  Only the database came over. World files the server keeps outside it (squad recruits,"
    echo "    bot stories, rule sets, launcher options) need Export-XIFOWorld.ps1 on the PC."
fi
echo "Done. Start the server and log in with the same account name and password as on the PC."
echo "The phone's previous world is saved in $backups."
EOF

    cat > /usr/local/bin/xifo-backup <<'EOF'
#!/usr/bin/env bash
# Save the world (database + world files) as one zip that xifo-import can bring back.
#   xifo-backup [auto|manual]
# Goes to Download/XIFO-Backups (Termux binds it in at /mnt/xifo-backups). Automatic backups older
# than 2 days are deleted after each new one; manual ones are kept.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh

kind="${1:-manual}"
case "$kind" in auto|preupdate) ;; *) kind=manual ;; esac
dir="$XIFO_BACKUP_MNT"
if ! { [ -d "$dir" ] && touch "$dir/.xifo-write-test" 2>/dev/null; }; then
    echo "XIFO_BACKUP_FAILED Termux can't reach Download/XIFO-Backups. Run termux-setup-storage in Termux and allow it."
    exit 1
fi
rm -f "$dir/.xifo-write-test"

stamp=$(date +%Y%m%d-%H%M%S)
tmp=/root/xifo-backup-tmp
rm -rf "$tmp"
mkdir -p "$tmp"
started=0
if ! db_running; then
    db_start || { echo "XIFO_BACKUP_FAILED the database did not start"; exit 1; }
    started=1
fi
if ! MYSQL_PWD="$(cat "$XIFO_PASS_FILE")" mariadb-dump --skip-ssl -h127.0.0.1 -uxi --hex-blob --single-transaction \
        --routines --triggers --add-drop-table xidb > "$tmp/xidb.sql" 2>"$tmp/dump.err"; then
    echo "XIFO_BACKUP_FAILED the database dump failed: $(head -c 300 "$tmp/dump.err")"
    [ "$started" = 1 ] && db_stop
    rm -rf "$tmp"
    exit 1
fi
[ "$started" = 1 ] && db_stop

name="xifo-$kind-$stamp.zip"
if ! python3 - "$XIFO_SRV" "$tmp/xidb.sql" "$tmp/$name" "$kind" <<'PY'
import os, re, subprocess, sys, time, zipfile
srv, sql, out, kind = sys.argv[1:5]
tracked = set(subprocess.run(['git', '-C', srv, 'ls-files', 'modules/custom/lua'],
                             capture_output=True, text=True).stdout.split('\n'))
skip = re.compile(r'^(kit_paths\.lua|mods_state\.lua|bots_chat_(in|out)\.txt|bots_chat_state\.json|coop_in\.txt|'
                  r'.*\.tmp|.*\.bak|.*\.before-.*)$')
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    z.write(sql, 'xidb.sql')
    lua = os.path.join(srv, 'modules', 'custom', 'lua')
    for n in sorted(os.listdir(lua)):
        rel = 'modules/custom/lua/' + n
        p = os.path.join(lua, n)
        if os.path.isfile(p) and rel not in tracked and not skip.match(n) and n.endswith(('.lua', '.txt', '.json')):
            z.write(p, 'world/' + rel)
    st = os.path.join(srv, 'settings')
    for n in sorted(os.listdir(st)):
        p = os.path.join(st, n)
        if os.path.isfile(p) and n.endswith('.lua') and n != 'network.lua':
            z.write(p, 'world/settings/' + n)
    base = os.path.join(st, '.launcher-base')
    if os.path.isdir(base):
        for n in sorted(os.listdir(base)):
            if n.endswith('.lua') and os.path.isfile(os.path.join(base, n)):
                z.write(os.path.join(base, n), 'world/settings/.launcher-base/' + n)
    z.writestr('launcher/phone-backup.txt', 'A backup made by the XIFO Server app: restoring it brings everything back.\n')
    rates = '/root/xifo-state/rates.json'
    if os.path.isfile(rates):
        z.write(rates, 'launcher/rates.json')
    # the open world: its settings (password kept only scrambled), who may visit, and its banner
    for rel in ('coop.json', 'hardcore.json', 'coop/banner.png'):
        p = os.path.join('/root/xifo-state', rel)
        if os.path.isfile(p):
            z.write(p, 'launcher/' + rel)
    z.writestr('README.txt', 'XI: Forever Offline phone backup (%s)\nmade: %s\nRestore: XIFO Server app > Backups, '
               'or xifo-import <this file> in Termux.\n' % (kind, time.strftime('%Y-%m-%d %H:%M:%S')))
PY
then
    echo "XIFO_BACKUP_FAILED could not write the zip"
    rm -rf "$tmp"
    exit 1
fi
# copy to the phone's storage, then rename, so a half-written file never looks like a backup
if ! cp "$tmp/$name" "$dir/$name.part" || ! mv "$dir/$name.part" "$dir/$name"; then
    rm -f "$dir/$name.part"
    rm -rf "$tmp"
    echo "XIFO_BACKUP_FAILED could not save to Download/XIFO-Backups (phone storage full?)"
    exit 1
fi
size=$(du -k "$dir/$name" | cut -f1)
rm -rf "$tmp"
date +%s > "$XIFO_LAST_BACKUP_FILE"
# keep 2 days of automatic backups (the one just made always stays)
find "$dir/" -maxdepth 1 -type f -name 'xifo-auto-*.zip' -mmin +2880 ! -name "$name" -delete 2>/dev/null
# keep the 3 newest backups made before updates
find "$dir/" -maxdepth 1 -type f -name 'xifo-preupdate-*.zip' -printf '%T@ %p\n' 2>/dev/null | sort -rn | tail -n +4 \
    | cut -d' ' -f2- | while IFS= read -r old; do rm -f "$old"; done
echo "XIFO_BACKUP Download/XIFO-Backups/$name ${size} KB"
EOF

    cat > /usr/local/bin/xifo-backup-loop <<'EOF'
#!/usr/bin/env bash
# Runs beside the server (xifo-run starts it, xifo-halt stops it): backs up every N hours,
# N from the XIFO Server app (/root/.xifo-backup-hours). Changes apply within a minute.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh
sleep 300   # let the map server finish loading first
while pgrep -x xi_map >/dev/null; do
    hours=$(head -n 1 "$XIFO_BACKUP_HOURS_FILE" 2>/dev/null | tr -dc '0-9')
    case "$hours" in
        2|4|6|12|24)
            last=$(head -n 1 "$XIFO_LAST_BACKUP_FILE" 2>/dev/null | tr -dc '0-9')
            now=$(date +%s)
            if [ -z "$last" ] || [ $((now - last)) -ge $((hours * 3600)) ]; then
                echo "$(date '+%F %T') backing up"
                if ! /usr/local/bin/xifo-backup auto; then
                    # try again in 15 minutes, not every minute
                    echo $((now - hours * 3600 + 900)) > "$XIFO_LAST_BACKUP_FILE"
                fi
            fi
            ;;
    esac
    "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_autosave.py" tick >>"$XIFO_LOGS/autosave.log" 2>&1 || true
    sleep 60
done
EOF

    cat > /usr/local/bin/xifo-update-run <<'EOF'
#!/usr/bin/env bash
# Update the server: stop it, back up, get Hurami's latest code, build, update the database, and start it again
# if it was running. Lines starting XIFO_UPDATE_ tell the app how it is going.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh

was_running=0
pgrep -x xi_map >/dev/null && was_running=1
echo "XIFO_UPDATE_STEP Stopping the server"
/usr/local/bin/xifo-halt

echo "XIFO_UPDATE_STEP Saving a backup first"
if [ -d "$XIFO_BACKUP_MNT" ]; then
    if ! /usr/local/bin/xifo-backup preupdate; then
        echo "XIFO_UPDATE_FAILED the backup before the update failed, so nothing was changed"
        exit 1
    fi
else
    echo "(Termux can't reach Download, so there is no backup this time: run termux-setup-storage)"
fi

echo "XIFO_UPDATE_STEP Getting the new version, building and updating the database"
if ! bash /usr/local/lib/xifo/setup.sh --inside; then
    echo "XIFO_UPDATE_FAILED the update stopped with an error (the lines above say where)"
    exit 1
fi
echo "XIFO_UPDATE_DONE $(git -C "$XIFO_SRV" rev-parse --short HEAD)"
if [ "$was_running" = 1 ]; then
    echo "XIFO_UPDATE_STEP Starting the server again"
    /usr/local/bin/xifo-run --bg
fi
EOF

    cat > /usr/local/bin/xifo-update-check <<'EOF'
#!/usr/bin/env bash
# Is there a newer server on GitHub? One JSON line. The commit message comes from GitHub's API when it answers.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh
cd "$XIFO_SRV" || { echo '{"ok":false,"error":"The server is not installed."}'; exit 1; }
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
EOF

    chmod 755 /usr/local/bin/xifo-run /usr/local/bin/xifo-halt /usr/local/bin/xifo-import-inner \
        /usr/local/bin/xifo-backup /usr/local/bin/xifo-backup-loop /usr/local/bin/xifo-update-run \
        /usr/local/bin/xifo-update-check
}

# The XIFO Server app's side: settings, options and status, called through Termux's xifo-ctl.
install_app_control() {
    cat > "$LIB_DIR/xifoctl.lua" <<'XIFOCTL_LUA_EOF'
@@XIFOCTL_LUA@@
XIFOCTL_LUA_EOF

    # the app's "Bot habits" switches (custom/late loads every file there, last; git leaves this untracked file alone)
    cat > "$XIFO_SRV/modules/custom/late/zz_xifo_phone_bot_habits.lua" <<'XIFO_BOT_HABITS_EOF'
@@BOT_HABITS_LUA@@
XIFO_BOT_HABITS_EOF
    luajit "$LIB_DIR/xifoctl.lua" "$XIFO_SRV" phone-defaults >/dev/null 2>&1 || true

    # the Rules tab: the PC launcher's Rules page, run with the launcher's own code
    cat > "$LIB_DIR/xifo_rules.py" <<'XIFO_RULES_EOF'
@@XIFO_RULES_PY@@
XIFO_RULES_EOF

    # the open world: the PC launcher's CO-OP hosting (open to anyone, OPEN WORLDS), run with the launcher's own code
    cat > "$LIB_DIR/xifo_coop.py" <<'XIFO_COOP_EOF'
@@XIFO_COOP_PY@@
XIFO_COOP_EOF

    # the server message in chat at every login (Config > SERVER_MESSAGE_IN_CHAT): a server module, copied in at start
    cat > "$LIB_DIR/xifo_server_message.lua" <<'XIFO_SERVMES_EOF'
@@XIFO_SERVMES_LUA@@
XIFO_SERVMES_EOF

    # the Performance card (Server > Status): the server's programs and what the phone lets Termux read
    cat > "$LIB_DIR/xifo_perf.py" <<'XIFO_PERF_EOF'
@@XIFO_PERF_PY@@
XIFO_PERF_EOF

    # the GM page: its helper, and the server module that runs the commands (copied in at start)
    cat > "$LIB_DIR/xifo_gm.py" <<'XIFO_GM_PY_EOF'
@@XIFO_GM_PY@@
XIFO_GM_PY_EOF
    cat > "$LIB_DIR/xifo_gm_queue.lua" <<'XIFO_GM_LUA_EOF'
@@XIFO_GM_LUA@@
XIFO_GM_LUA_EOF

    # the IPv6 bridge (Players connect over: IPv6), the same file as the launcher's
    cat > "$LIB_DIR/launcher_bridge6.py" <<'XIFO_BRIDGE6_EOF'
@@XIFO_BRIDGE6_PY@@
XIFO_BRIDGE6_EOF

    # the relay server's setup script (for a rented server with a public address, see the app's address setting)
    cat > "$LIB_DIR/xifo-relay.sh" <<'XIFO_RELAY_EOF'
@@XIFO_RELAY_SH@@
XIFO_RELAY_EOF

    # the character saves: save and restore a player's character, and the auto-save watcher
    cat > "$LIB_DIR/xifo_autosave.py" <<'XIFO_AUTOSAVE_EOF'
@@XIFO_AUTOSAVE_PY@@
XIFO_AUTOSAVE_EOF

    # the auction house stocking: the launcher's ah_sim (phone copy with a stock-only mode) and its price files
    mkdir -p "$LIB_DIR/ah"
    cat > "$LIB_DIR/ah/xifo_ah_sim.py" <<'XIFO_AH_EOF'
@@XIFO_AH_PY@@
XIFO_AH_EOF
    cat > "$LIB_DIR/ah/ah_npc_prices.json" <<'XIFO_AH_NPC_EOF'
@@XIFO_AH_NPC_JSON@@
XIFO_AH_NPC_EOF
    cat > "$LIB_DIR/ah/ah_famous_prices.json" <<'XIFO_AH_FAMOUS_EOF'
@@XIFO_AH_FAMOUS_JSON@@
XIFO_AH_FAMOUS_EOF
    cat > "$LIB_DIR/ah/ah_craft_prices.json" <<'XIFO_AH_CRAFT_EOF'
@@XIFO_AH_CRAFT_JSON@@
XIFO_AH_CRAFT_EOF

    # the players' characters (list, delete), with the launcher's own code
    cat > "$LIB_DIR/xifo_chars.py" <<'XIFO_CHARS_EOF'
@@XIFO_CHARS_PY@@
XIFO_CHARS_EOF
    say "Writing the server's rules (XIFO's defaults the first time; your own settings are kept)"
    if ! python3 -I "$LIB_DIR/xifo_rules.py" start > /root/xifo-rules-setup.log 2>&1; then
        warn "The rules couldn't be written yet: $(tail -c 300 /root/xifo-rules-setup.log)"
        python3 -I "$LIB_DIR/xifo_rules.py" migrate >/dev/null 2>&1 || true
    fi

    cat > "$LIB_DIR/xifo_accounts.py" <<'XIFO_ACCOUNTS_EOF'
@@XIFO_ACCOUNTS_PY@@
XIFO_ACCOUNTS_EOF

    cat > /usr/local/bin/xifo-ctl-inner <<'EOF'
#!/usr/bin/env bash
# Commands for the XIFO Server app. Termux's xifo-ctl sends every argument base64-encoded with an x in front,
# so spaces and quotes in a setting arrive intact.
set -uo pipefail
# shellcheck disable=SC1091
. /usr/local/lib/xifo/common.sh
show_log() {   # show_log <name> <lines>: the last lines of one server log (the phone's log command)
    local which="$1" n="$2" f=""
    case "$which" in
        map)                          f=$(ls -t "$XIFO_SRV"/log/map-server-*.log 2>/dev/null | head -n 1) ;;
        world|connect|search|profile) f="$XIFO_SRV/log/$which-server.log" ;;
        db)                           f="$XIFO_LOGS/mariadb.log" ;;
        bridge6)                      f="$XIFO_LOGS/bridge6.log" ;;
        coop)                         f="$XIFO_LOGS/coop.log" ;;
        *) echo "unknown log $which"; return 1 ;;
    esac
    if [ -n "$f" ] && [ -f "$f" ]; then
        tail -n "$n" "$f" | sed -E 's/\x1b\[[0-9;]*[A-Za-z]//g'
    else
        echo "(no $which log yet)"
    fi
}

all_logs() {   # all_logs <lines per log>: every server log in ONE list, each line tagged with its log, in time order
    # (2026-12-23) a line that starts with a date and time is put in that order; a line without one stays
    # right after the line before it in its own log. Ends with the newest lines of all of them.
    local n="$1" k f
    local -a files=()
    for k in map world connect search db bridge6 coop; do
        case "$k" in
            map)     f=$(ls -t "$XIFO_SRV"/log/map-server-*.log 2>/dev/null | head -n 1) ;;
            world)   f="$XIFO_SRV/log/world-server.log" ;;
            connect) f="$XIFO_SRV/log/connect-server.log" ;;
            search)  f="$XIFO_SRV/log/search-server.log" ;;
            db)      f="$XIFO_LOGS/mariadb.log" ;;
            bridge6) f="$XIFO_LOGS/bridge6.log" ;;
            coop)    f="$XIFO_LOGS/coop.log" ;;
        esac
        [ -n "$f" ] && [ -f "$f" ] && files+=("$k:$f")
    done
    [ "${#files[@]}" -eq 0 ] && { echo "(no server logs yet)"; return 0; }
    local tmp; tmp=$(mktemp)
    local idx=0 entry name path
    for entry in "${files[@]}"; do
        name="${entry%%:*}"; path="${entry#*:}"
        idx=$((idx + 1))
        tail -n "$n" "$path" | sed -E 's/\x1b\[[0-9;]*[A-Za-z]//g' \
            | awk -v name="$name" -v idx="$idx" '
                BEGIN { ts = "0000-00-00 00:00:00"; seq = 0 }
                {
                    if (match($0, /^\[?[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}/)) {
                        t = substr($0, RSTART, RLENGTH)
                        gsub(/[\[]/, "", t); sub("T", " ", t)
                        ts = t
                    }
                    seq++
                    printf "%s\t%03d%06d\t[%s] %s\n", ts, idx, seq, name, $0
                }' >> "$tmp"
    done
    sort -s -t $'\t' -k1,1 -k2,2 "$tmp" | tail -n "$((n * 3))" | cut -f3-
    rm -f "$tmp"
}


decoded=()
for a in "$@"; do
    decoded+=("$(printf '%s' "${a#x}" | base64 -d 2>/dev/null)")
done
set -- "${decoded[@]}"

cmd="${1:-status}"
[ $# -gt 0 ] && shift

case "$cmd" in
    status)
        procs=""
        for s in xi_connect xi_search xi_profile xi_world xi_map; do
            if pgrep -x "$s" >/dev/null; then procs+="$s=1 "; else procs+="$s=0 "; fi
        done
        db=0
        zoneip=""
        if db_running; then
            db=1
            zoneip=$(xi_mysql xidb -N -e "SELECT zoneip FROM zone_settings WHERE zoneport <> 0 LIMIT 1;" 2>/dev/null)
        fi
        XIFO_PROCS="$procs" XIFO_DB="$db" XIFO_DETECTED="$(detect_ip)" XIFO_IPMODE="$(address_mode)" \
            XIFO_IP="$(resolve_address cached)" XIFO_TAILSCALE="$(detect_tailscale)" \
            XIFO_FINGERPRINT="$(python3 "$XIFO_LIB/xifo_accounts.py" fingerprint "$XIFO_SRV/login.cert" 2>/dev/null)" \
            XIFO_ZONEIP="$zoneip" exec luajit "$XIFO_LIB/xifoctl.lua" "$XIFO_SRV" status
        ;;
    ip)
        # ip auto | tailscale | public | <address>
        a="${1:-auto}"
        case "$a" in
            auto)
                rm -f "$XIFO_IP_FILE"
                ;;
            tailscale)
                if [ -z "$(detect_tailscale)" ]; then
                    echo '{"ok":false,"error":"Tailscale isn'"'"'t connected on this phone. Install the Tailscale app, sign in and connect, then try again."}'
                    exit 1
                fi
                echo tailscale > "$XIFO_IP_FILE"
                ;;
            public)
                if [ -z "$(detect_public)" ]; then
                    echo '{"ok":false,"error":"Couldn'"'"'t look up your public address (no internet?)."}'
                    exit 1
                fi
                echo public > "$XIFO_IP_FILE"
                ;;
            ipv6)
                if [ -z "$(detect_ipv6)" ]; then
                    echo '{"ok":false,"error":"This phone has no IPv6 address on its network right now. Your router has to hand out IPv6 (Starlink does, with your own router in bypass mode when the router has IPv6 switched on)."}'
                    exit 1
                fi
                echo ipv6 > "$XIFO_IP_FILE"
                ;;
            relay)
                # ip relay <the relay server's public address>
                r="${2:-}"
                if [[ ! "$r" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
                    echo '{"ok":false,"error":"Type the relay server'"'"'s address, like 203.0.113.7"}'
                    exit 1
                fi
                case "$r" in
                    10.*|127.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|100.6[4-9].*|100.[7-9][0-9].*|100.1[01][0-9].*|100.12[0-7].*)
                        echo '{"ok":false,"error":"That is a private or Tailscale address. Type the relay server'"'"'s public address (the one its setup printed at the end)."}'
                        exit 1 ;;
                esac
                if [ -z "$(detect_tailscale)" ]; then
                    echo '{"ok":false,"error":"Tailscale isn'"'"'t connected on this phone. The relay reaches the phone over Tailscale: install the Tailscale app, sign in and connect, then try again."}'
                    exit 1
                fi
                echo "relay:$r" > "$XIFO_IP_FILE"
                ;;
            *)
                if [[ ! "$a" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
                    echo '{"ok":false,"error":"That is not an address like 192.168.1.20"}'
                    exit 1
                fi
                echo "$a" > "$XIFO_IP_FILE"
                ;;
        esac
        echo '{"ok":true}'
        ;;
    log)
        which="${1:-map}"
        n="${2:-120}"
        [[ "$n" =~ ^[0-9]+$ ]] || n=120
        if [ "$which" = all ]; then
            all_logs "$n"
        else
            show_log "$which" "$n" || exit 1
        fi
        ;;
    accounts|account-add|account-password)
        # player accounts (not the bot players' accounts); the database is started for this if it is off
        db_lock
        started=0
        if ! db_running; then
            db_start >/dev/null 2>&1 || { echo '{"ok":false,"error":"The database did not start."}'; exit 1; }
            started=1
        fi
        MYSQL_PWD="$(cat "$XIFO_PASS_FILE")" python3 "$XIFO_LIB/xifo_accounts.py" "$cmd" "$@"
        rc=$?
        [ "$started" = 1 ] && db_stop
        exit $rc
        ;;
    online)
        # who is in the game now (only while the server runs: the database is not started for this)
        if ! db_running; then
            echo '{"ok": true, "running": false, "players": [], "bots": 0}'
            exit 0
        fi
        exec "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" online
        ;;
    ah)
        # the auction house stocking (the Rules tab's dropdown): off, stock (lists items) or stock-buy (also buys listings)
        if [ "${1:-json}" = mode ]; then
            case "${2:-}" in
                off|stock|stock-buy) ;;
                *) echo '{"ok":false,"error":"The auction house mode must be off, stock or stock-buy."}'; exit 1 ;;
            esac
            mkdir -p /root/xifo-state
            echo "$2" > /root/xifo-state/ah-mode
            if pgrep -x xi_map >/dev/null; then ah_sync; fi
        fi
        ah_json
        ;;
    chars|char|char-delete|account-delete|char-jail|char-free|account-ban|account-unban)
        # the players' characters (Server tab, Players); deleting one uses the launcher's own code, after a backup
        db_lock
        started=0
        if ! db_running; then
            db_start >/dev/null 2>&1 || { echo '{"ok":false,"error":"The database did not start."}'; exit 1; }
            started=1
        fi
        case "$cmd" in
            chars)          "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" list ;;
            char)           "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_autosave.py" "$@" ;;
            char-delete)    "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" delete "$@" ;;
            account-delete) "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" account-delete "$@" ;;
            char-jail)      "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" jail "$@" ;;
            char-free)      "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" free "$@" ;;
            account-ban)    "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" ban "$@" ;;
            account-unban)  "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_chars.py" unban "$@" ;;
        esac
        rc=$?
        [ "$started" = 1 ] && db_stop
        exit $rc
        ;;
    update-check)
        exec /usr/local/bin/xifo-update-check
        ;;
    update-config)
        # update-config [on|off]: install updates by themselves while the server is stopped
        case "${1:-}" in
            on|off) echo "$1" > "$XIFO_AUTO_UPDATE_FILE" ;;
            "") ;;
            *) echo '{"ok":false,"error":"on or off"}'; exit 1 ;;
        esac
        auto=false
        [ "$(head -n 1 "$XIFO_AUTO_UPDATE_FILE" 2>/dev/null)" = on ] && auto=true
        printf '{"ok":true,"auto":%s}\n' "$auto"
        ;;
    backup-config)
        # backup-config [hours]: read (and set) how often automatic backups run
        if [ $# -gt 0 ]; then
            case "$1" in
                0|2|4|6|12|24) echo "$1" > "$XIFO_BACKUP_HOURS_FILE" ;;
                *) echo '{"ok":false,"error":"Choose off, 2, 4, 6, 12 or 24 hours"}'; exit 1 ;;
            esac
        fi
        hours=$(head -n 1 "$XIFO_BACKUP_HOURS_FILE" 2>/dev/null | tr -dc '0-9')
        last=$(head -n 1 "$XIFO_LAST_BACKUP_FILE" 2>/dev/null | tr -dc '0-9')
        storage=false
        [ -d "$XIFO_BACKUP_MNT" ] && storage=true
        printf '{"ok":true,"hours":%s,"last":%s,"storage":%s}\n' "${hours:-0}" "${last:-0}" "$storage"
        ;;
    import-list)
        # what can be imported: Download (bound at /mnt/xifo-dl) and Download/XIFO-Backups
        python3 - <<'PY'
import json, os, re
base = '/mnt/xifo-dl'
items = []
def add(rel, kind):
    p = os.path.join(base, rel)
    st = os.stat(p)
    items.append({'path': rel, 'name': os.path.basename(rel), 'kind': kind, 'size': st.st_size, 'time': int(st.st_mtime)})
if os.path.isdir(base):
    for n in os.listdir(base):
        low = n.lower()
        if os.path.isfile(os.path.join(base, n)) and (low.endswith('.sql') or low.endswith('.sql.gz')
                or (low.endswith('.zip') and (low.startswith('xifo-') or low.startswith('xidb')))):
            add(n, 'download')
    b = os.path.join(base, 'XIFO-Backups')
    if os.path.isdir(b):
        for n in os.listdir(b):
            if n.startswith('xifo-') and n.endswith('.zip') and os.path.isfile(os.path.join(b, n)):
                add('XIFO-Backups/' + n, 'auto' if n.startswith('xifo-auto-') else
                    'preupdate' if n.startswith('xifo-preupdate-') else 'backup')
items.sort(key=lambda i: -i['time'])
print(json.dumps({'ok': True, 'storage': os.path.isdir(base), 'items': items}))
PY
        ;;
    set)
        luajit "$XIFO_LIB/xifoctl.lua" "$XIFO_SRV" "$cmd" "$@"
        rc=$?
        # (1.18) a Config tab value for a Rules rate is set in the Rules tab too (its answer above is the app's)
        if [ "$rc" = 0 ] && [ "$#" -ge 3 ]; then
            python3 -I "$XIFO_LIB/xifo_rules.py" config-sync "$1" "$2" "$3" >/dev/null 2>&1 || true
        fi
        exit "$rc"
        ;;
    files|settings|reset|world|world-set)
        exec luajit "$XIFO_LIB/xifoctl.lua" "$XIFO_SRV" "$cmd" "$@"
        ;;
    rules|rules-set|rules-preset)
        exec python3 -I "$XIFO_LIB/xifo_rules.py" "$cmd" "$@"
        ;;
    coop)
        exec "$XIFO_VENV/bin/python" -I "$XIFO_LIB/xifo_coop.py" "$@"
        ;;
    perf)
        exec python3 -I "$XIFO_LIB/xifo_perf.py"
        ;;
    gm-list)
        exec python3 -I "$XIFO_LIB/xifo_gm.py" list
        ;;
    gm-run)
        # gm-run <player> <command...>: the server's module runs it as that player (the server must be running)
        exec python3 -I "$XIFO_LIB/xifo_gm.py" run "$@"
        ;;
    relay-script)
        # the relay server's setup script, with this phone's Tailscale address filled in
        ts=$(detect_tailscale)
        if [ -z "$ts" ]; then
            echo "XIFO_ERROR Tailscale isn't connected on this phone. Connect it first: the relay reaches the phone over Tailscale."
            exit 1
        fi
        sed "s/@@PHONE@@/$ts/" "$XIFO_LIB/xifo-relay.sh"
        ;;
    relay-check)
        # can the relay's address reach this phone's world? (the same way a player's PC would)
        exec python3 -I "$XIFO_LIB/xifo_coop.py" relay-check "$(resolve_address)" "$(detect_tailscale)" \
            "$(pgrep -x xi_connect >/dev/null && echo 1 || echo 0)"
        ;;
    *)
        echo '{"ok":false,"error":"unknown command"}'
        exit 1
        ;;
esac
EOF
    chmod 755 /usr/local/bin/xifo-ctl-inner
}

inside_progress() {   # the Termux side's progress file, when the setup bound it in
    if [ -d /mnt/xifo ] && [ -f /mnt/xifo/progress ]; then PROGRESS=/mnt/xifo/progress; fi
}

inside_tools() {
    [ "$(id -u)" = 0 ] || die "Run inside Ubuntu as root (proot-distro login does this)."
    inside_progress
    write_common
    # shellcheck disable=SC1091
    . "$LIB_DIR/common.sh"
    if pgrep -x xi_map >/dev/null 2>&1 || pgrep -f '[x]ifo-run' >/dev/null 2>&1; then
        die "Stop the server first (its start script is one of the files that change)."
    fi
    local self
    self=$(readlink -f "$0")
    [ "$self" = "$LIB_DIR/setup.sh" ] || cp "$self" "$LIB_DIR/setup.sh"
    get_launcher_kit
    install_ubuntu_helpers
    install_app_control
    db_stop
}

inside_main() {
    [ "$(id -u)" = 0 ] || die "Run inside Ubuntu as root (proot-distro login does this)."
    inside_progress
    [ "$(uname -m)" = aarch64 ] || warn "Expected an ARM64 phone, got $(uname -m). Carrying on."

    write_common
    # shellcheck disable=SC1091
    . "$LIB_DIR/common.sh"

    # Keep a copy so xifo-update can rerun the setup later.
    local self
    self=$(readlink -f "$0")
    [ "$self" = "$LIB_DIR/setup.sh" ] || cp "$self" "$LIB_DIR/setup.sh"

    install_packages
    setup_mariadb
    get_source
    get_launcher_kit
    setup_python
    write_settings
    build_server
    setup_database
    install_ubuntu_helpers
    install_app_control
    db_stop

    say "Server installed in $XIFO_SRV"
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    case "${1:-}" in
        --inside) inside_main ;;
        --inside-tools) inside_tools ;;
        --tools)  termux_tools ;;
        "")       termux_main ;;
        *)        die "Unknown option: $1" ;;
    esac
fi
