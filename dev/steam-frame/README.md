# Steam Frame Setup (ARM64 SteamOS + native xi-on-anything VR + XIMenu)

This folder holds the `linux/arm64` build and deployment tools for running XI: Forever Offline natively on Valve's Steam Frame using `xi-on-anything` (Vulkan + OpenXR, no Wine/Proton/FEX required for the VR client).

## 1. Prepare Steam Frame for SSH / rsync

1. Open **Steam Settings > System** and turn on **Enable Developer Mode**.
2. Open **Steam Settings > Developer** and click **Set User Password** (sets the password for user `steamos`).
3. If SSH does not answer, open Konsole in Desktop Mode and run:
   ```sh
   sudo systemctl enable --now sshd
   ```
4. From your Mac, copy your SSH key once:
   ```sh
   ssh-copy-id steamos@frame.local
   ```

## 2. Build linux-arm64 Tarballs Locally on Apple Silicon Mac

Install a container runtime on macOS (recommended: **OrbStack**, or **Colima**). Because both Apple Silicon and Steam Frame are `arm64`, the Ubuntu containers build natively with no CPU emulation.

```sh
./dev/steam-frame/build_arm64.sh v0.0.0-frame
./dev/steam-frame/build_xi_on_anything_arm64.sh v0.0.0-frame
```

This produces in `dist/steam-frame/`:
- `xi-forever-offline-server-<tag>-linux-arm64.tar.gz` (5 server binaries + bundled `.so` libs)
- `xi-forever-offline-<tag>-linux-arm64.tar.gz` (PyInstaller launcher + `lib/mariadb-compat/` + bundled `ximenu/`)
- `xi-on-anything-vr-<tag>-linux-arm64.tar.gz` (native ARM64 `host64` Vulkan/OpenXR VR client)
- `SHA256SUMS-linux-arm64.txt`

## 3. Deploy to Steam Frame

```sh
# Dry run first:
./dev/steam-frame/deploy_to_frame.sh --dry-run

# Real transfer (includes ~16 GB SquareEnix folder once):
./dev/steam-frame/deploy_to_frame.sh

# Later updates without re-copying SquareEnix:
./dev/steam-frame/deploy_to_frame.sh --no-game
```

## 4. First-Run Setup on Steam Frame

Start the launcher in Desktop Mode:

```sh
cd /home/steamos/XIForeverOffline
./XI-Forever-Offline
```

In the setup wizard:
- Pick `/home/steamos/SquareEnix` for the game folder.
- Keep **Small** world and local AI chat **Off** (preserves 16 GB RAM headroom for VR).
- **XIMenu** is selected by default on Steam Frame when bundled.
- Setup automatically picks up the local `linux-arm64` server tarball, downloads `linux-aarch64` MariaDB, applies `lib/mariadb-compat/`, configures `steam_frame_client = "xionanything"`, and syncs XIMenu and `/vr` (`vrmenu.lua`).

## 5. Runtime Controls & Keyboard

- Use `/vr` in-game (or double-grip on the controller) to tune AA/TAA/FXAA, RCAS sharpening, shadow maps, eye-tracked VRS foveation, visibility mask, per-eye frustum culling, refresh rate, and UI panel placement.
- `xifo-vr-keyboard` bridges SteamVR's virtual keyboard overlay to native `host64`.
- To opt out of native VR and launch flat `Ashita-cli.exe` via Proton instead, set `steam_frame_client = "proton"` in `config.json` or `XIFO_STEAM_FRAME_CLIENT=proton`.
