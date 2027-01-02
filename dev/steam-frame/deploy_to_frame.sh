#!/usr/bin/env bash
# Deploy built linux-arm64 XI: Forever Offline artifacts (and optionally SquareEnix/) to a Steam Frame over SSH/rsync.
#
# Usage:
#   ./dev/steam-frame/deploy_to_frame.sh [options]
#
# Options:
#   --host HOST       Steam Frame hostname or IP (default: frame.local)
#   --user USER       SSH username (default: steamos)
#   --dest PATH       Remote kit directory (default: /home/steamos/XIForeverOffline)
#   --game-dir PATH   Local SquareEnix folder (default: ~/XIForeverOffline/prefix/drive_c/Program Files (x86)/PlayOnline/SquareEnix)
#   --no-game         Skip copying the ~16 GB SquareEnix folder
#   --dry-run         Show rsync actions without transferring files
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
KIT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
DIST_DIR="$KIT_DIR/dist/steam-frame"

HOST="frame.local"
USER_NAME="steamos"
DEST="/home/steamos/XIForeverOffline"
GAME_DIR="$HOME/XIForeverOffline/prefix/drive_c/Program Files (x86)/PlayOnline/SquareEnix"
COPY_GAME=1
DRY_RUN=""

while [ $# -gt 0 ]; do
  case "$1" in
    --host) HOST="$2"; shift 2 ;;
    --user) USER_NAME="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --game-dir) GAME_DIR="$2"; shift 2 ;;
    --no-game) COPY_GAME=0; shift ;;
    --dry-run) DRY_RUN="--dry-run"; shift ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

TARGET="${USER_NAME}@${HOST}"
KIT_TAR="$(ls -1t "$DIST_DIR"/xi-forever-offline-*-linux-arm64.tar.gz 2>/dev/null | grep -v server | head -n 1 || true)"
SRV_TAR="$(ls -1t "$DIST_DIR"/xi-forever-offline-server-*-linux-arm64.tar.gz 2>/dev/null | head -n 1 || true)"

if [ -z "$KIT_TAR" ] || [ -z "$SRV_TAR" ]; then
  echo "ERROR: Missing linux-arm64 tarballs in $DIST_DIR. Run ./dev/steam-frame/build_arm64.sh first." >&2
  exit 1
fi

RSYNC_OPTS=(-avz --progress)
if [ -n "$DRY_RUN" ]; then
  RSYNC_OPTS+=("$DRY_RUN")
fi

echo "==> Target: $TARGET"
echo "==> Kit tarball: $(basename "$KIT_TAR")"
echo "==> Server tarball: $(basename "$SRV_TAR")"

ssh "$TARGET" "mkdir -p '$DEST/downloads/server'"

rsync "${RSYNC_OPTS[@]}" "$KIT_TAR" "$TARGET:$DEST/downloads/"
rsync "${RSYNC_OPTS[@]}" "$SRV_TAR" "$TARGET:$DEST/downloads/server/"

if ls "$DIST_DIR"/mariadb-*-linux-aarch64.tar.gz >/dev/null 2>&1; then
  echo "==> Copying portable linux-aarch64 MariaDB tarball..."
  ssh "$TARGET" "mkdir -p '$DEST/downloads/mariadb'"
  rsync "${RSYNC_OPTS[@]}" "$DIST_DIR"/mariadb-*-linux-aarch64.tar.gz "$TARGET:$DEST/downloads/mariadb/"
fi

XOA_TAR="$(ls -1t "$DIST_DIR"/xi-on-anything-vr-*-linux-arm64.tar.gz 2>/dev/null | head -n 1 || true)"
if [ -n "$XOA_TAR" ]; then
  echo "==> Copying native ARM64 xi-on-anything VR client: $(basename "$XOA_TAR")"
  ssh "$TARGET" "mkdir -p '$DEST/downloads/xi-on-anything'"
  rsync "${RSYNC_OPTS[@]}" "$XOA_TAR" "$TARGET:$DEST/downloads/xi-on-anything/"
  if [ -z "$DRY_RUN" ]; then
    ssh "$TARGET" "tar -xzf '$DEST/downloads/xi-on-anything/$(basename "$XOA_TAR")' -C '$DEST' && chmod +x '$DEST/xi-on-anything/host64'"
  fi
fi

if [ -z "$DRY_RUN" ]; then
  echo "==> Extracting kit tarball on Steam Frame..."
  ssh "$TARGET" "tar -xzf '$DEST/downloads/$(basename "$KIT_TAR")' -C '$DEST' --strip-components=1 && chmod +x '$DEST/XI-Forever-Offline'"
fi

if [ "$COPY_GAME" -eq 1 ]; then
  if [ -d "$GAME_DIR" ]; then
    REMOTE_GAME="$(dirname "$DEST")/SquareEnix"
    echo "==> Syncing SquareEnix game files to $TARGET:$REMOTE_GAME..."
    ssh "$TARGET" "mkdir -p '$REMOTE_GAME'"
    rsync "${RSYNC_OPTS[@]}" "$GAME_DIR/" "$TARGET:$REMOTE_GAME/"
  else
    echo "WARNING: SquareEnix folder not found at $GAME_DIR (pass --game-dir or --no-game)." >&2
  fi
fi

cat <<EOF

==> Deploy finished. On the Steam Frame:
    cd "$DEST"
    ./XI-Forever-Offline

    Setup will automatically:
    - Use the local linux-arm64 server tarball in downloads/server/
    - Download portable linux-aarch64 MariaDB and apply lib/mariadb-compat/
    - Use Steam Frame's built-in ARM64 Proton + FEX-Emu runtime
    - Sync bundled XIMenu into Ashita and native xi-on-anything data dir
    - Launch native ARM64 xi-on-anything (host64) in Vulkan/OpenXR VR mode
EOF
