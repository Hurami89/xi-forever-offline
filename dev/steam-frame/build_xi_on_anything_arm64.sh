#!/usr/bin/env bash
# Build native linux/arm64 xi-on-anything VR client (host64 + bundled libs)
# for Valve Steam Frame (ARM64 SteamOS, Vulkan 1.3 + in-process OpenXR).
#
# Usage:
#   ./dev/steam-frame/build_xi_on_anything_arm64.sh [version-tag]
#
# Environment overrides:
#   XI_ON_ANYTHING_DIR  Path to local xi-on-anything fork (default: ../xi-on-anything)
#   GAME_DIR            Local FINAL FANTASY XI dir (default: ~/XIForeverOffline/.../FINAL FANTASY XI)
#   IMAGE               Docker image tag (default: xi-frame-vr:ubuntu24-arm64)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
KIT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROJECTS_DIR="$(cd "$KIT_DIR/.." && pwd)"
XOA_DIR="${XI_ON_ANYTHING_DIR:-$PROJECTS_DIR/xi-on-anything}"
GAME_DIR="${GAME_DIR:-$HOME/XIForeverOffline/prefix/drive_c/Program Files (x86)/PlayOnline/SquareEnix/FINAL FANTASY XI}"
IMAGE="${IMAGE:-xi-frame-vr:ubuntu24-arm64}"
TAG="${1:-v0.0.0-frame}"
OUT_DIR="$KIT_DIR/dist/steam-frame"
TAR_NAME="xi-on-anything-vr-${TAG}-linux-arm64.tar.gz"

if [ ! -d "$XOA_DIR" ]; then
  echo "ERROR: xi-on-anything repo not found at $XOA_DIR (set XI_ON_ANYTHING_DIR)." >&2
  exit 1
fi
if [ ! -f "$GAME_DIR/FFXiMain.dll" ]; then
  echo "ERROR: FFXiMain.dll not found at $GAME_DIR (set GAME_DIR)." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

echo "==> Ensuring Docker image $IMAGE (linux/arm64)..."
docker build --platform linux/arm64 -f "$XOA_DIR/platforms/steam-frame/Dockerfile" -t "$IMAGE" "$XOA_DIR/platforms/steam-frame"

echo "==> Building native ARM64 XI_VR host64 and packaging $TAR_NAME..."
docker run --rm --platform linux/arm64 \
  -v "$XOA_DIR:/src:rw" \
  -v "$GAME_DIR:/game:ro" \
  -v "$OUT_DIR:/out:rw" \
  -e XI_VR=1 \
  -e "TAR_NAME=$TAR_NAME" \
  -w /src \
  "$IMAGE" bash -euo pipefail -c '
    python3 tools/build_posix.py prepare --game /game
    python3 tools/build_posix.py host64 --game /game
    file build/host64 | grep -q "ARM aarch64"

    STAGE="/tmp/xoa-vr-pkg"
    rm -rf "$STAGE"
    mkdir -p "$STAGE/xi-on-anything/lib" "$STAGE/xi-on-anything/assets"
    cp -f build/host64 "$STAGE/xi-on-anything/host64"
    chmod +x "$STAGE/xi-on-anything/host64"

    # Bundle non-core runtime .so libs alongside host64 and set $ORIGIN/lib rpath.
    ldd build/host64 | awk "/=> \// {print \$3}" | while read -r so; do
      base="$(basename "$so")"
      case "$base" in
        libc.so.*|libm.so.*|libpthread.so.*|libdl.so.*|librt.so.*|libgcc_s.so.*|libstdc++.so.*|libvulkan.so.*|ld-linux-*.so.*)
          continue
          ;;
        libSDL3.so*|libopenxr_loader.so*|libjsoncpp.so*)
          cp -L "$so" "$STAGE/xi-on-anything/lib/$base"
          ;;
      esac
    done
    patchelf --set-rpath "\$ORIGIN/lib" "$STAGE/xi-on-anything/host64"
    for so in "$STAGE/xi-on-anything/lib"/*.so*; do
      if [ -f "$so" ]; then
        patchelf --set-rpath "\$ORIGIN" "$so"
      fi
    done

    if [ -d assets ]; then
      cp -a assets/. "$STAGE/xi-on-anything/assets/"
    fi
    if [ -f runtime.json ]; then
      cp -f runtime.json "$STAGE/xi-on-anything/runtime.json"
    fi

    tar -czf "/out/$TAR_NAME" -C "$STAGE" xi-on-anything
    rm -rf "$STAGE"
    (cd /out && sha256sum "$TAR_NAME")
  '

echo "==> Done: $OUT_DIR/$TAR_NAME"
