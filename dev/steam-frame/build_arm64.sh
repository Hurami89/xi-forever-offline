#!/usr/bin/env bash
# Build portable linux/arm64 server and kit tarballs for Valve Steam Frame.
# Runs on Apple Silicon macOS (via Colima/OrbStack docker) or Linux arm64 (including CI).
# Host source repositories are mounted read-only so macOS Mach-O binaries and build trees are untouched.
#
# Usage:
#   ./dev/steam-frame/build_arm64.sh [--kit-only] [version-tag]
#
# Environment overrides:
#   SERVER_DIR     Path to xi-forever-offline-server (default: ../xi-forever-offline-server)
#   SERVER_BRANCH  Server git branch to build (default: dev)
#   IMAGE          Docker image tag (default: xifo-frame-builder:ubuntu22-arm64)
#
# Output:
#   dist/steam-frame/xi-forever-offline-<tag>-linux-arm64.tar.gz
#   dist/steam-frame/xi-forever-offline-server-<tag>-linux-arm64.tar.gz
#   dist/steam-frame/SHA256SUMS-linux-arm64.txt
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
KIT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROJECTS_DIR="$(cd "$KIT_DIR/.." && pwd)"
SERVER_DIR="${SERVER_DIR:-$PROJECTS_DIR/xi-forever-offline-server}"
SERVER_BRANCH="${SERVER_BRANCH:-dev}"
KIT_ONLY=0
TAG="v0.0.0-frame"
for arg in "$@"; do
  case "$arg" in
    --kit-only) KIT_ONLY=1 ;;
    *) TAG="$arg" ;;
  esac
done
IMAGE="${IMAGE:-xifo-frame-builder:ubuntu22-arm64}"
OUT_DIR="$KIT_DIR/dist/steam-frame"

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker not found. On macOS, install Docker CLI + Colima (or OrbStack)." >&2
  exit 1
fi

if [ ! -d "$SERVER_DIR" ]; then
  echo "ERROR: server repo not found at $SERVER_DIR (set SERVER_DIR)." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

echo "==> Building $IMAGE (linux/arm64)..."
docker build --platform linux/arm64 -f "$SCRIPT_DIR/Dockerfile.arm64" -t "$IMAGE" "$SCRIPT_DIR"

MOUNTS=(
  -v "$KIT_DIR:/workspace/kit:ro"
  -v "$SERVER_DIR:/workspace/server:ro"
  -v "$OUT_DIR:/workspace/out:rw"
)

echo "==> Compiling server binaries ($SERVER_BRANCH), launcher, and packaging linux-arm64 tarballs (kit_only=$KIT_ONLY)..."
docker run --rm --platform linux/arm64 \
  "${MOUNTS[@]}" \
  -e "TAG=$TAG" \
  -e "SERVER_BRANCH=$SERVER_BRANCH" \
  -e "KIT_ONLY=$KIT_ONLY" \
  "$IMAGE" bash -euo pipefail -c '
    rm -rf /tmp/build-kit /tmp/out-kit
    mkdir -p /tmp/out-kit

    if [ "$KIT_ONLY" -eq 0 ]; then
      echo "==> Cloning server branch $SERVER_BRANCH into /tmp/build-server..."
      rm -rf /tmp/build-server /tmp/out-server /tmp/verify-server
      mkdir -p /tmp/out-server /tmp/verify-server
      git clone --branch "$SERVER_BRANCH" --single-branch --no-hardlinks /workspace/server /tmp/build-server

      echo "==> Linking populated submodules from host checkout..."
      for sub in navmeshes ximeshes; do
        if [ -d "/workspace/server/$sub" ]; then
          rm -rf "/tmp/build-server/$sub"
          ln -s "/workspace/server/$sub" "/tmp/build-server/$sub"
        fi
      done
      if [ -f /tmp/build-server/.gitmodules ]; then
        git -C /tmp/build-server config -f .gitmodules --get-regexp "^submodule\..*\.path$" 2>/dev/null | while read -r _key subpath; do
          if [ -d "/workspace/server/$subpath" ] && [ ! -L "/tmp/build-server/$subpath" ]; then
            rm -rf "/tmp/build-server/$subpath"
            mkdir -p "$(dirname "/tmp/build-server/$subpath")"
            ln -s "/workspace/server/$subpath" "/tmp/build-server/$subpath"
          fi
        done || true
      fi
    fi

    echo "==> Copying kit into /tmp/build-kit (excluding host build/cache artifacts)..."
    mkdir -p /tmp/build-kit
    tar -C /workspace/kit \
      --exclude=./dist \
      --exclude=./build \
      --exclude=./.venv \
      --exclude=./downloads \
      --exclude=./backups \
      --exclude=./logs \
      --exclude=./Era-DATs \
      --exclude=./dat-backup \
      --exclude=./.xwin-cache \
      --exclude=./lib/mariadb-compat \
      --exclude=./XI-Forever-Offline \
      --exclude=./Game \
      --exclude=./prefix \
      --exclude=./mariadb \
      --exclude=./proton \
      -cf - . | tar -C /tmp/build-kit -xf -

    # Stage uncommitted allow-listed changes inside /tmp/build-kit so git ls-files includes them.
    # Avoid invoking git-lfs during staging; the copied working tree already has the files on disk.
    git -C /tmp/build-kit \
      -c filter.lfs.process= \
      -c filter.lfs.clean=cat \
      -c filter.lfs.smudge=cat \
      -c filter.lfs.required=false \
      add -A

    if [ "$KIT_ONLY" -eq 0 ]; then
      echo "==> Building server targets (xi_connect, xi_world, xi_search, xi_profile, xi_map)..."
      cd /tmp/build-server
      if [ -f tools/requirements.txt ]; then
        python3 -m pip install --no-cache-dir -r tools/requirements.txt || true
      fi
      CC=clang-20 CXX=clang++-20 cmake -S /tmp/build-server -B /tmp/build-server/build-linux-arm64 -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DXI_PORTABLE_LINUX=ON \
        -DCMAKE_LINKER_TYPE=LLD
      cmake --build /tmp/build-server/build-linux-arm64 --config Release -j"$(nproc)" \
        --target xi_connect xi_world xi_search xi_profile xi_map

      for bin in xi_connect xi_world xi_search xi_profile xi_map; do
        if [ -f "/tmp/build-server/build-linux-arm64/$bin" ]; then
          cp -f "/tmp/build-server/build-linux-arm64/$bin" "/tmp/build-server/$bin"
        fi
        if [ ! -f "/tmp/build-server/$bin" ]; then
          echo "ERROR: expected binary missing: /tmp/build-server/$bin" >&2
          exit 1
        fi
        file "/tmp/build-server/$bin"
        file "/tmp/build-server/$bin" | grep -q "ARM aarch64"
      done

      if ! ls /tmp/build-server/scripts/enum/*.codegen.lua >/dev/null 2>&1; then
        echo "ERROR: scripts/enum/*.codegen.lua missing after build" >&2
        exit 1
      fi

      echo "==> Packaging linux-arm64 server tarball..."
      python3 /tmp/build-kit/package_server.py "$TAG" \
        --server /tmp/build-server \
        --platform linux \
        --arch arm64 \
        --bundle-libs \
        --out /tmp/out-server
    else
      echo "==> Skipping server build (--kit-only)."
    fi

    echo "==> Copying aarch64 mariadb-compat libs and building XI-Forever-Offline launcher..."
    rm -rf /tmp/build-kit/lib/mariadb-compat
    mkdir -p /tmp/build-kit/lib/mariadb-compat
    cp -a /opt/mariadb-compat/. /tmp/build-kit/lib/mariadb-compat/

    cd /tmp/build-kit
    PYTHON=python3 bash build_release.sh
    file /tmp/build-kit/XI-Forever-Offline
    file /tmp/build-kit/XI-Forever-Offline | grep -q "ARM aarch64"

    echo "==> Packaging linux-arm64 kit tarball..."
    if [ -f "${OPENVR_HEADERS:-/opt/steamvr/tools/hellovr_vulkan_linux/src/openvr/headers}/openvr_capi.h" ] && [ -f /tmp/build-kit/dev/steam-frame/vr-keyboard/build_vr_keyboard.sh ]; then
      echo "==> Building lib/xifo-vr-keyboard..."
      mkdir -p /tmp/build-kit/lib
      bash /tmp/build-kit/dev/steam-frame/vr-keyboard/build_vr_keyboard.sh /tmp/build-kit/lib/xifo-vr-keyboard
    fi
    KIT_ARGS=(--platform linux --arch arm64 --out /tmp/out-kit)
    python3 /tmp/build-kit/package_kit.py "$TAG" "${KIT_ARGS[@]}"

    echo "==> Copying artifacts and writing combined SHA256SUMS-linux-arm64.txt..."
    KIT_TAR_NAME="xi-forever-offline-${TAG}-linux-arm64.tar.gz"
    SRV_TAR_NAME="xi-forever-offline-server-${TAG}-linux-arm64.tar.gz"
    cp -f "/tmp/out-kit/$KIT_TAR_NAME" "/workspace/out/$KIT_TAR_NAME"
    if [ "$KIT_ONLY" -eq 0 ]; then
      cp -f "/tmp/out-server/$SRV_TAR_NAME" "/workspace/out/$SRV_TAR_NAME"
    fi
    (
      cd /workspace/out
      if [ -f "$SRV_TAR_NAME" ]; then
        sha256sum "$KIT_TAR_NAME" "$SRV_TAR_NAME" > SHA256SUMS-linux-arm64.txt
      else
        sha256sum "$KIT_TAR_NAME" > SHA256SUMS-linux-arm64.txt
      fi
    )

    if [ "$KIT_ONLY" -eq 0 ]; then
      echo "==> Verifying packaged server tarball shared library resolution..."
      tar -xzf "/workspace/out/$SRV_TAR_NAME" -C /tmp/verify-server
      SRV_ROOT="/tmp/verify-server/xi-forever-offline-server-${TAG}"
      bad=0
      for p in "$SRV_ROOT/xi_connect" "$SRV_ROOT/xi_world" "$SRV_ROOT/xi_search" "$SRV_ROOT/xi_profile" "$SRV_ROOT/xi_map" "$SRV_ROOT"/lib/*; do
        if [ -f "$p" ]; then
          if ldd "$p" | grep -q "not found"; then
            echo "ERROR: missing shared library in $p" >&2
            ldd "$p" >&2
            bad=1
          fi
        fi
      done
      if [ "$bad" -ne 0 ]; then
        exit 1
      fi
    fi

    echo "==> Verifying kit tarball contents..."
    tar -tzf "/workspace/out/$KIT_TAR_NAME" > /tmp/kit-list.txt
    REQUIRED_ENTRIES=(
      "XI Forever Offline/XI-Forever-Offline"
      "XI Forever Offline/launcher_steam_frame.py"
      "XI Forever Offline/lib/mariadb-compat/"
    )
    for req in "${REQUIRED_ENTRIES[@]}"; do
      if ! grep -q "$req" /tmp/kit-list.txt; then
        echo "ERROR: missing expected entry in kit tarball: $req" >&2
        exit 1
      fi
    done

    echo "==> Running unit tests inside linux/arm64 container..."
    cd /tmp/build-kit
    python3 dev/steam-frame/test_steam_frame.py
  '

if [ "$KIT_ONLY" -eq 0 ]; then
  echo "==> Building portable linux-aarch64 MariaDB tarball..."
  OUT_DIR="$OUT_DIR" "$SCRIPT_DIR/build_mariadb_arm64.sh"
fi

echo
echo "==> Done. Artifacts in $OUT_DIR:"
ls -lh "$OUT_DIR"
