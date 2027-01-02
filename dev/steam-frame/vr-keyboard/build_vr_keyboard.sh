#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$SCRIPT_DIR/xifo_vr_keyboard.c"
OUT="${1:-$SCRIPT_DIR/xifo-vr-keyboard}"

HEADERS="${OPENVR_HEADERS:-}"
if [ -z "$HEADERS" ]; then
  for cand in \
    "/opt/steamvr/tools/hellovr_vulkan_linux/src/openvr/headers" \
    "$HOME/.local/share/Steam/steamapps/common/SteamVR/tools/hellovr_vulkan_linux/src/openvr/headers"; do
    if [ -f "$cand/openvr_capi.h" ]; then
      HEADERS="$cand"
      break
    fi
  done
fi

if [ -z "$HEADERS" ] || [ ! -f "$HEADERS/openvr_capi.h" ]; then
  echo "ERROR: openvr_capi.h not found. Set OPENVR_HEADERS to directory containing openvr_capi.h." >&2
  exit 1
fi

CC="${CC:-}"
if [ -z "$CC" ]; then
  if command -v gcc >/dev/null 2>&1; then
    CC=gcc
  elif command -v clang >/dev/null 2>&1; then
    CC=clang
  else
    echo "ERROR: neither gcc nor clang found." >&2
    exit 1
  fi
fi

"$CC" -O2 -Wall -Wextra -I"$HEADERS" "$SRC" -o "$OUT" -ldl -lpthread -lm
chmod +x "$OUT"
echo "Built $OUT"
