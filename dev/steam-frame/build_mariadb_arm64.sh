#!/usr/bin/env bash
# Build a portable mariadb-<version>-linux-aarch64.tar.gz from the official mariadb:11.4 (linux/arm64) image.
# MariaDB's REST API does not publish generic linux-aarch64 tarballs, so we assemble one with all non-system libs
# bundled in lib/ (launcher_setup.mariadb_env prepends mariadb/lib to LD_LIBRARY_PATH).
#
# Usage:
#   ./dev/steam-frame/build_mariadb_arm64.sh
#
# Output:
#   dist/steam-frame/mariadb-<version>-linux-aarch64.tar.gz
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
KIT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
OUT_DIR="${OUT_DIR:-$KIT_DIR/dist/steam-frame}"
IMAGE="${MARIADB_IMAGE:-mariadb:11.4}"

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker not found. Start Colima (or OrbStack) first." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

echo "==> Assembling portable linux-aarch64 MariaDB tarball from $IMAGE..."
docker run --rm --platform linux/arm64 \
  -v "$OUT_DIR:/workspace/out:rw" \
  "$IMAGE" bash -euo pipefail -c '
    VER="$(mariadbd --version | sed -nE "s/.*Ver ([0-9]+\.[0-9]+\.[0-9]+).*/\1/p" | head -n 1)"
    if [ -z "$VER" ]; then
      echo "ERROR: could not detect MariaDB version" >&2
      mariadbd --version >&2
      exit 1
    fi
    NAME="mariadb-${VER}-linux-aarch64"
    PKG="/tmp/pkg/${NAME}"
    rm -rf /tmp/pkg /tmp/test-data
    mkdir -p "$PKG/bin" "$PKG/lib/plugin" "$PKG/share"

    echo "==> Packaging MariaDB $VER ($NAME)..."
    for prog in mariadbd mariadb mariadb-admin mariadb-dump my_print_defaults resolveip mariadb-install-db; do
      src="$(command -v "$prog" || true)"
      if [ -n "$src" ]; then
        cp -L "$src" "$PKG/bin/$prog"
        chmod 0755 "$PKG/bin/$prog"
      else
        echo "WARNING: optional binary not found: $prog" >&2
      fi
    done

    # Compatibility symlinks
    [ -e "$PKG/bin/mariadbd" ] && ln -sf mariadbd "$PKG/bin/mysqld"
    [ -e "$PKG/bin/mariadb" ] && ln -sf mariadb "$PKG/bin/mysql"
    [ -e "$PKG/bin/mariadb-admin" ] && ln -sf mariadb-admin "$PKG/bin/mysqladmin"
    [ -e "$PKG/bin/mariadb-dump" ] && ln -sf mariadb-dump "$PKG/bin/mysqldump"
    ln -sf bin "$PKG/sbin"

    # Share data (errmsg.sys, charsets, bootstrap SQL)
    if [ -d /usr/share/mysql ]; then
      cp -a /usr/share/mysql/. "$PKG/share/"
    fi
    if [ -d /usr/share/mariadb ]; then
      cp -a --update=none /usr/share/mariadb/. "$PKG/share/" || true
    fi
    ln -sf . "$PKG/share/mysql"
    ln -sf . "$PKG/share/mariadb"

    # Plugins
    for pdir in /usr/lib/mysql/plugin /usr/lib/aarch64-linux-gnu/mariadb*/plugin; do
      if [ -d "$pdir" ]; then
        cp -aL "$pdir"/. "$PKG/lib/plugin/"
      fi
    done

    # Bundle non-system shared libraries into lib/
    is_system_lib() {
      case "$1" in
        linux-vdso*|ld-linux*|libc.so*|libm.so*|libdl.so*|libpthread.so*|librt.so*|libresolv.so*|libutil.so*|libgcc_s.so*|libstdc++.so*)
          return 0 ;;
        *)
          return 1 ;;
      esac
    }

    collect_deps() {
      local bin="$1"
      (ldd "$bin" 2>/dev/null || true) | awk "/=> \// {print \$1, \$3}" | while read -r soname path; do
        if ! is_system_lib "$soname" && [ -f "$path" ] && [ ! -f "$PKG/lib/$soname" ]; then
          cp -L "$path" "$PKG/lib/$soname"
          chmod 0755 "$PKG/lib/$soname"
        fi
      done
    }

    for f in "$PKG/bin/"*; do
      if [ -f "$f" ] && [ ! -L "$f" ]; then
        collect_deps "$f"
      fi
    done

    # Transitive pass for bundled libraries and plugins
    for pass in 1 2; do
      for f in "$PKG/lib/"*.so* "$PKG/lib/plugin/"*.so*; do
        if [ -f "$f" ] && [ ! -L "$f" ]; then
          collect_deps "$f"
        fi
      done
    done

    echo "==> Verifying mariadb-install-db with --basedir inside container..."
    LD_LIBRARY_PATH="$PKG/lib" "$PKG/bin/mariadb-install-db" \
      --no-defaults \
      --basedir="$PKG" \
      --datadir=/tmp/test-data \
      --auth-root-authentication-method=normal \
      --skip-test-db \
      --user=root
    rm -rf /tmp/test-data

    echo "==> Writing /workspace/out/${NAME}.tar.gz..."
    tar -C /tmp/pkg -czf "/workspace/out/${NAME}.tar.gz" "$NAME"
    ls -lh "/workspace/out/${NAME}.tar.gz"
    sha256sum "/workspace/out/${NAME}.tar.gz"
  '
