"""Steam Frame (ARM64 SteamOS + native xi-on-anything Vulkan/OpenXR VR) support.

No GUI code here so it can be unit-tested on its own. All Steam Frame logic lives in this module so edits
to shared launcher files stay small and easy to merge with upstream.
"""

import json
import os
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import time

DEFAULT_VR_EYE_SCALE = 1.25


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def is_arm64(machine=None):
    """True on ARM64 / aarch64 hosts."""
    arch = (platform.machine() if machine is None else machine) or ""
    return arch.strip().lower() in ("aarch64", "arm64")


def is_steam_frame(os_release=None, board=None, machine=None, env=None):
    """True on Valve Steam Frame (ARM64 SteamOS) or when explicitly enabled via env flags."""
    env = os.environ if env is None else env
    if env.get("XIFO_STEAM_FRAME") == "1" or env.get("SteamFrame") == "1":
        return True
    if machine is None and not sys.platform.startswith("linux"):
        return False
    if not is_arm64(machine):
        return False
    board_name = (_read("/sys/class/dmi/id/board_name") if board is None else board).strip().lower()
    if board_name in ("jupiter", "galileo"):
        return False
    text = _read("/etc/os-release") if os_release is None else os_release
    if re.search(r'(?m)^ID="?steamos"?\s*$', text):
        return True
    return any(tok in board_name for tok in ("frame", "deckard", "fremont"))


# ----- built-in ARM64 Proton + FEX-Emu discovery -----
def find_steam_root(home=None, env=None):
    """Return the first existing Steam installation directory, or None."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    candidates = [
        env.get("STEAM_COMPAT_CLIENT_INSTALL_PATH", ""),
        os.path.join(home, ".local", "share", "Steam"),
        os.path.join(home, ".steam", "steam"),
        os.path.join(home, ".steam", "root"),
    ]
    for path in candidates:
        if path and os.path.isdir(path):
            return path
    return None


def _proton_sort_key(path):
    name = os.path.basename(path).lower()
    if "arm64" in name or "frame" in name or "fex" in name:
        tier = 3
    elif "experimental" in name:
        tier = 2
    else:
        tier = 1
    nums = [int(x) for x in re.findall(r"\d+", name)] or [0]
    return (tier, nums, name)


def find_system_proton(home=None, extra_roots=None, env=None):
    """Discover Steam Frame's built-in ARM64 Proton (or XIFO_STEAM_FRAME_PROTON override)."""
    env = os.environ if env is None else env
    override = env.get("XIFO_STEAM_FRAME_PROTON", "").strip()
    if override and os.path.isfile(os.path.join(override, "proton")):
        return override

    search_dirs = []
    steam_root = find_steam_root(home=home, env=env)
    if steam_root:
        search_dirs.append(os.path.join(steam_root, "steamapps", "common"))
        search_dirs.append(os.path.join(steam_root, "compatibilitytools.d"))
    for extra in extra_roots or ():
        if extra:
            search_dirs.append(extra)

    found = []
    seen = set()
    for base in search_dirs:
        if not os.path.isdir(base):
            continue
        try:
            entries = os.listdir(base)
        except OSError:
            continue
        for entry in entries:
            cand = os.path.join(base, entry)
            real = os.path.realpath(cand)
            if real in seen:
                continue
            proton_script = os.path.join(cand, "proton")
            if os.path.isfile(proton_script):
                seen.add(real)
                found.append(cand)
    if not found:
        return None
    found.sort(key=_proton_sort_key)
    return found[-1]


def compat_data_path(kit):
    """STEAM_COMPAT_DATA_PATH root (matches launcher_linux.prefix_path(kit))."""
    return os.path.join(kit, "prefix")


def wineprefix_path(kit):
    """Valve's proton script puts the Wine prefix under <STEAM_COMPAT_DATA_PATH>/pfx."""
    return os.path.join(compat_data_path(kit), "pfx")


def _merge_dll_overrides(*parts):
    items = []
    for part in parts:
        for token in str(part or "").split(";"):
            tok = token.strip()
            if tok and tok not in items:
                items.append(tok)
    return ";".join(items)


def frame_proton_env(kit, cfg, proton_dir=None, base=None):
    """Environment for running Windows executables via Steam Frame's built-in Proton + FEX-Emu."""
    import launcher_linux as ll

    env = dict(os.environ if base is None else base)
    ll.fix_frozen_environment(env)
    cfg = cfg or {}
    compat = compat_data_path(kit)
    pfx = wineprefix_path(kit)
    steam_root = find_steam_root(env=env) or os.path.expanduser("~/.local/share/Steam")
    overrides = [env.get("WINEDLLOVERRIDES", ""), ll.VC_OVERRIDES]
    env.update({
        "STEAM_COMPAT_DATA_PATH": compat,
        "STEAM_COMPAT_CLIENT_INSTALL_PATH": steam_root,
        "WINEPREFIX": pfx,
        "PROTON_NO_D8VK": env.get("PROTON_NO_D8VK", "1"),
        "PROTON_USE_XALIA": env.get("PROTON_USE_XALIA", "0"),
        "WINEDEBUG": env.get("WINEDEBUG", "-all"),
        "WINEDLLOVERRIDES": _merge_dll_overrides(*overrides),
    })
    env.setdefault("PULSE_LATENCY_MSEC", "60")
    if proton_dir:
        env["PROTONPATH"] = proton_dir
    if cfg.get("proton_log"):
        env["PROTON_LOG"] = "1"
        env["PROTON_LOG_DIR"] = os.path.join(kit, "logs")
    for key, value in (cfg.get("proton_env") or {}).items():
        env[str(key)] = str(value)
    return env


def run_windows(kit, cfg, args, cwd=None, log_file=None, wait=True, timeout=None, popen=subprocess.Popen, verb="waitforexitandrun"):
    """Run a Windows executable inside the Steam Frame Proton prefix."""
    import launcher_linux as ll

    proton = find_system_proton()
    if not proton:
        raise RuntimeError(
            "Steam Frame Proton runtime was not found. Install Proton (or Proton - Experimental) in Steam, "
            "or set XIFO_STEAM_FRAME_PROTON."
        )
    proton_script = os.path.join(proton, "proton")
    run_args = ["cmd.exe", "/c", "ver"] if list(args) == ["createprefix"] else list(args)
    cmd = [proton_script, verb] + run_args
    os.makedirs(compat_data_path(kit), exist_ok=True)
    env = frame_proton_env(kit, cfg, proton_dir=proton)
    proc = popen(
        cmd,
        cwd=cwd or kit,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=log_file or subprocess.DEVNULL,
        stderr=subprocess.STDOUT if log_file else subprocess.DEVNULL,
        start_new_session=True,
    )
    if not wait:
        return proc
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        ll.kill_tree(proc.pid)
        raise RuntimeError(f"{os.path.basename(run_args[0])} did not finish in {timeout} seconds.")


def _ensure_frame_vc_runtime(kit, cfg, log=print, run=None, fetch=None):
    """Install Microsoft's 32-bit Visual C++ runtime into <compat>/pfx/ once."""
    import launcher_thirdparty as tp
    import launcher_linux as ll

    pfx = wineprefix_path(kit)
    stamp = os.path.join(pfx, ll.VC_STAMP)
    if os.path.isfile(stamp):
        return False
    run = run or (lambda args, **kw: run_windows(kit, cfg, args, **kw))
    exe = os.path.join(kit, "downloads", "vc_redist.x86.exe")
    try:
        log("Installing Microsoft's Visual C++ runtime into the Steam Frame Proton prefix...")
        tp.download_file(ll.VC_RUNTIME_URL, exe, log=log, fetch=fetch)
        os.makedirs(os.path.join(kit, "logs"), exist_ok=True)
        with open(os.path.join(kit, "logs", "proton-setup.log"), "ab") as out:
            code = run([exe, "/install", "/quiet", "/norestart"], log_file=out, timeout=900)
        if code not in (0, None, 1638, 3010):
            raise RuntimeError(f"its installer ended with code {code}")
    except Exception as problem:
        log(f"The Visual C++ runtime could not be installed ({problem}); Wine's own is used. PLAY tries again next time.")
        return False
    finally:
        try:
            os.remove(exe)
        except OSError:
            pass
    os.makedirs(pfx, exist_ok=True)
    with open(stamp, "w", encoding="utf-8") as handle:
        json.dump({"url": ll.VC_RUNTIME_URL, "code": code}, handle)
    return True


def prepare_prefix(kit, cfg, log=print, run=None, fetch=None):
    """Create the Steam Frame Proton prefix (pfx/drive_c) and register PlayOnline + FFXI."""
    import launcher_linux as ll

    run = run or (lambda args, **kw: run_windows(kit, cfg, args, **kw))
    pfx = wineprefix_path(kit)
    drive_c = os.path.join(pfx, "drive_c")
    stamp_path = os.path.join(pfx, ll.PREFIX_STAMP)
    paths = ll.game_paths(cfg, kit)
    proton_name = os.path.basename(find_system_proton() or "")
    want = {
        "paths": paths,
        "proton": proton_name,
        "registry": len(ll.sandbox_registry_text(cfg.get("ashita_dir", ""))),
        "steam_frame": True,
    }
    try:
        with open(stamp_path, encoding="utf-8") as handle:
            have = json.load(handle)
    except (OSError, ValueError):
        have = {}
    if have == want and os.path.isdir(drive_c):
        return _ensure_frame_vc_runtime(kit, cfg, log=log, run=run, fetch=fetch)

    os.makedirs(compat_data_path(kit), exist_ok=True)
    os.makedirs(os.path.join(kit, "logs"), exist_ok=True)
    with open(os.path.join(kit, "logs", "proton-setup.log"), "ab") as out:
        if not os.path.isdir(drive_c):
            log("Creating Steam Frame Proton prefix (first start may take a minute)...")
            code = run(["createprefix"], log_file=out, timeout=1800)
            if not os.path.isdir(drive_c):
                raise RuntimeError(f"Steam Frame Proton could not create pfx/drive_c (code {code}); see logs/proton-setup.log.")
        log("Registering PlayOnline and FINAL FANTASY XI inside Steam Frame Proton prefix...")
        reg = os.path.join(pfx, ll.REGISTRY_FILE)
        with open(reg, "w", encoding="utf-16", newline="") as handle:
            handle.write(ll.registry_file_text(ll.sandbox_registry_text(cfg.get("ashita_dir", "")), paths))
        regedit = os.path.join(drive_c, "windows", "syswow64", "regedit.exe")
        tool = regedit if os.path.isfile(regedit) else "regedit"
        code = run([tool, "/S", ll.windows_path(reg)], log_file=out, timeout=300)
        if code not in (0, None):
            raise RuntimeError(f"Registering the game in Steam Frame Proton failed (code {code}); see logs/proton-setup.log.")
    os.makedirs(pfx, exist_ok=True)
    with open(stamp_path, "w", encoding="utf-8") as handle:
        json.dump(want, handle, indent=1)
    _ensure_frame_vc_runtime(kit, cfg, log=log, run=run, fetch=fetch)
    return True


def _read_cstr(data, pos):
    """Read a NUL-terminated UTF-8 string from binary VDF bytes."""
    end = data.find(b"\x00", pos)
    if end < 0:
        return None, len(data)
    return data[pos:end].decode("utf-8", errors="replace"), end + 1


def _parse_vdf_map(data, pos=0):
    """Parse a Steam binary VDF map starting at pos until 0x08 or EOF."""
    out = {}
    length = len(data)
    while pos < length:
        kind = data[pos]
        pos += 1
        if kind == 0x08:
            return out, pos
        key, pos = _read_cstr(data, pos)
        if key is None:
            return out, length
        key_l = key.lower()
        if kind == 0x00:
            sub, pos = _parse_vdf_map(data, pos)
            out[key_l] = sub
        elif kind == 0x01:
            val, pos = _read_cstr(data, pos)
            if val is None:
                return out, length
            out[key_l] = val
        elif kind == 0x02:
            if pos + 4 > length:
                return out, length
            out[key_l] = struct.unpack_from("<I", data, pos)[0]
            pos += 4
        elif kind in (0x03, 0x04, 0x06):
            if pos + 4 > length:
                return out, length
            pos += 4
        elif kind == 0x05:
            end = pos
            while end + 1 < length and data[end:end + 2] != b"\x00\x00":
                end += 2
            if end + 1 >= length:
                return out, length
            out[key_l] = data[pos:end].decode("utf-16le", errors="replace")
            pos = end + 2
        elif kind == 0x07:
            if pos + 8 > length:
                return out, length
            pos += 8
        else:
            return out, length
    return out, pos


def parse_steam_shortcuts(data):
    """Parse Steam userdata shortcuts.vdf bytes into a list of shortcut dicts."""
    root, _ = _parse_vdf_map(data, 0)
    shortcuts = root.get("shortcuts")
    if not isinstance(shortcuts, dict):
        return []
    return [v for v in shortcuts.values() if isinstance(v, dict)]


def resolve_steam_shortcut_info(app_id, kit=None, home=None, env=None):
    """Return (name, icon) from Steam's shortcuts.vdf matching app_id or kit launcher exe."""
    app_str = str(app_id or "").strip()
    target_appid = (int(app_str) & 0xFFFFFFFF) if (app_str.isdigit() and app_str != "0") else None
    steam_root = find_steam_root(home=home, env=env)
    if not steam_root:
        return None, None
    userdata = os.path.join(steam_root, "userdata")
    if not os.path.isdir(userdata):
        return None, None
    candidates = []
    try:
        for profile in os.listdir(userdata):
            vdf = os.path.join(userdata, profile, "config", "shortcuts.vdf")
            if os.path.isfile(vdf):
                try:
                    mtime = os.path.getmtime(vdf)
                except OSError:
                    mtime = 0.0
                candidates.append((mtime, vdf))
    except OSError:
        return None, None
    candidates.sort(reverse=True)
    target_exe = os.path.realpath(os.path.join(kit, "XI-Forever-Offline")) if kit else None
    exe_match = None
    for _, vdf_path in candidates:
        try:
            with open(vdf_path, "rb") as handle:
                entries = parse_steam_shortcuts(handle.read())
        except OSError:
            continue
        for entry in entries:
            name = str(entry.get("appname") or "").strip() or None
            icon = str(entry.get("icon") or "").strip() or None
            if target_appid is not None and entry.get("appid") == target_appid:
                return name, icon
            if exe_match is None and target_exe:
                raw_exe = str(entry.get("exe") or "").strip().strip('"')
                if raw_exe and (
                    os.path.realpath(raw_exe) == target_exe
                    or raw_exe.replace("\\", "/").endswith("/XI-Forever-Offline")
                ):
                    exe_match = (name, icon)
    return exe_match if exe_match is not None else (None, None)


def vr_app_identity(kit, cfg=None, home=None, env=None):
    """Resolve (app_key, app_name, app_image) for SteamVR registration."""
    env = os.environ if env is None else env
    app_id = str(env.get("SteamAppId") or env.get("STEAM_COMPAT_APP_ID") or "").strip()
    app_key = f"steam.app.{app_id}" if (app_id.isdigit() and app_id != "0") else ""
    shortcut_name, shortcut_icon = resolve_steam_shortcut_info(app_id, kit=kit, home=home, env=env)
    override_name = str((cfg or {}).get("vr_app_name") or "").strip()
    app_name = override_name or shortcut_name or "Final Fantasy XI"
    fallback_icon = os.path.join(kit, "assets", "ui", "icon.png") if kit else ""
    if shortcut_icon and os.path.isfile(shortcut_icon):
        app_image = shortcut_icon
    elif fallback_icon and os.path.isfile(fallback_icon):
        app_image = fallback_icon
    else:
        app_image = ""
    return app_key, app_name, app_image


_VR_KB_PROC = None


def start_vr_keyboard(kit, cfg, log_file, popen=subprocess.Popen):
    """Start the native ARM64 SteamVR virtual keyboard bridge if installed."""
    global _VR_KB_PROC
    if (cfg or {}).get("vr_keyboard") is False or os.environ.get("XIFO_NO_VR_KEYBOARD") == "1":
        return None
    kb_bin = os.path.join(kit, "lib", "xifo-vr-keyboard")
    if not os.path.isfile(kb_bin):
        return None
    if _VR_KB_PROC is not None and _VR_KB_PROC.poll() is None:
        return _VR_KB_PROC
    app_key, app_name, app_image = vr_app_identity(kit, cfg=cfg)
    args = [kb_bin, "--app-name", app_name]
    if app_key:
        args.extend(["--app-key", app_key])
    if app_image:
        args.extend(["--app-image", app_image])
    proc = popen(args, stdout=log_file, stderr=log_file, close_fds=True)
    _VR_KB_PROC = proc
    return proc


def stop_vr_keyboard():
    """Terminate the native SteamVR virtual keyboard bridge if running."""
    global _VR_KB_PROC
    if _VR_KB_PROC is not None:
        try:
            _VR_KB_PROC.terminate()
            _VR_KB_PROC.wait(timeout=3)
        except Exception:
            try:
                _VR_KB_PROC.kill()
            except Exception:
                pass
        _VR_KB_PROC = None


def configure_vr_boot_ini(boot_path):
    """Disable FFXI's hardware mouse cursor (0021 = 0) under [ffxi.registry] for VR."""
    if not os.path.isfile(boot_path):
        return False
    with open(boot_path, "rb") as handle:
        raw = handle.read()
    text = raw.decode("utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    in_registry = False
    registry_idx = -1
    registry_end = len(lines)
    updated_key = False
    changed = False

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_registry:
                registry_end = i
                in_registry = False
            if stripped.lower() == "[ffxi.registry]":
                in_registry = True
                registry_idx = i
            continue
        if in_registry and stripped and not stripped.startswith((";", "#")) and "=" in stripped:
            key, val = stripped.split("=", 1)
            if key.strip() == "0021":
                updated_key = True
                if val.strip() != "0":
                    lines[i] = "0021 = 0"
                    changed = True

    if not updated_key:
        if registry_idx >= 0:
            lines.insert(registry_end, "0021 = 0")
        else:
            if lines and lines[-1].strip():
                lines.append("")
            lines.append("[ffxi.registry]")
            lines.append("0021 = 0")
        changed = True

    if not changed:
        return False
    trailing = newline if text.endswith(("\r\n", "\n")) else ""
    out_text = newline.join(lines) + trailing
    with open(boot_path, "wb") as handle:
        handle.write(out_text.encode("utf-8"))
    return True


def configure_vr_gamepad_boot_ini(boot_path, kit=None):
    """Ensure Steam Frame boot INI has Western Xbox XInput padmode000/padsin000 defaults.

    Without padsin000, FFXI uses its JP default XInput layout where B=Confirm and A=Cancel.
    Respects user-configured non-default mappings and custom launcher_gamepad configs.
    """
    if not boot_path or not os.path.isfile(boot_path):
        return False
    from launcher_gamepad import clean as gp_clean, load as gp_load, pad_buttons, pad_mode

    if kit is not None:
        gp_cfg = gp_load(kit)
        if gp_cfg.get("managed"):
            return False

    try:
        with open(boot_path, "rb") as handle:
            raw = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return False

    newline = "\r\n" if "\r\n" in raw else "\n"
    trailing = newline if raw.endswith(("\r\n", "\n")) else ""
    lines = raw.splitlines()
    section_re = re.compile(r"^\s*\[([^\]]+)\]\s*$")
    kv_re = re.compile(r"^(\s*)([^=\s]+)(\s*=\s*)(.*)$")

    in_ffxi = False
    sec_start = None
    sec_end = len(lines)
    padmode_idx = None
    padsin_idx = None
    padsin_val = ""

    for idx, line in enumerate(lines):
        sec_m = section_re.match(line)
        if sec_m:
            if in_ffxi:
                sec_end = idx
                break
            if sec_m.group(1).strip().lower() == "ffxi.registry":
                in_ffxi = True
                sec_start = idx
            continue
        if in_ffxi:
            kv_m = kv_re.match(line)
            if kv_m:
                key = kv_m.group(2).strip().lower()
                if key == "padmode000":
                    padmode_idx = idx
                elif key == "padsin000":
                    padsin_idx = idx
                    padsin_val = kv_m.group(4).strip()

    if sec_start is None:
        return False

    default_vals = gp_clean({"managed": True, "enabled": True, "type": "xbox", "confirm_right": False})
    default_padmode = pad_mode(default_vals)
    default_padsin = pad_buttons(default_vals)
    changed = False

    if padsin_idx is not None and (padsin_val == "" or padsin_val.startswith("-1")):
        kv_m = kv_re.match(lines[padsin_idx])
        prefix = f"{kv_m.group(1)}{kv_m.group(2)}{kv_m.group(3)}"
        lines[padsin_idx] = f"{prefix}{default_padsin}"
        changed = True
    elif padsin_idx is None:
        insert_at = sec_end
        while insert_at > sec_start + 1 and lines[insert_at - 1].strip() == "":
            insert_at -= 1
        lines.insert(insert_at, f"padsin000 = {default_padsin}")
        sec_end += 1
        changed = True

    if padmode_idx is None:
        insert_at = sec_end
        while insert_at > sec_start + 1 and lines[insert_at - 1].strip() == "":
            insert_at -= 1
        lines.insert(insert_at, f"padmode000 = {default_padmode}")
        changed = True

    if not changed:
        return False

    out_text = newline.join(lines) + trailing
    with open(boot_path, "wb") as handle:
        handle.write(out_text.encode("utf-8"))
    return True


def start_game(kit, cfg, ashita_dir, boot, log_file, popen=subprocess.Popen, sleep_fn=time.sleep):
    """Start native xi-on-anything VR client when installed, else flat Ashita-cli.exe via Proton."""
    del sleep_fn
    if use_native_vr_client(kit, cfg):
        return start_native_vr_game(kit, cfg, ashita_dir, boot=boot, log_file=log_file, popen=popen)
    cli = os.path.join(ashita_dir, "Ashita-cli.exe")
    if not os.path.isfile(cli):
        raise RuntimeError(f"Missing {cli}")
    try:
        boot_path = os.path.join(ashita_dir, "config", "boot", boot)
        configure_vr_gamepad_boot_ini(boot_path, kit=kit)
    except Exception as problem:
        msg = f"[steam-frame] warning: pre-launch setup error: {problem}\n"
        try:
            if log_file is not None:
                data = msg.encode("utf-8", errors="replace") if "b" in getattr(log_file, "mode", "") else msg
                log_file.write(data)
                log_file.flush()
        except Exception:
            pass
    return run_windows(kit, cfg, [cli, boot], cwd=ashita_dir, log_file=log_file, wait=False, popen=popen)


def stop_game(kit, cfg=None):
    """Stop native host64, xifo-vr-keyboard, and any fallback Proton game processes."""
    import launcher_linux as ll

    stop_native_vr_game()
    stop_vr_keyboard()
    for pid in ll.pids_named("host64") + ll.pids_named("xiloader") + ll.pids_named("Ashita-cli") + ll.pids_named("xifo-vr-keyboard"):
        ll.signal_pids([pid], signal.SIGTERM)
    proton = find_system_proton()
    wineserver = os.path.join(proton, "files", "bin", "wineserver") if proton else None
    if wineserver and os.path.isfile(wineserver):
        env = dict(os.environ)
        ll.fix_frozen_environment(env)
        env["WINEPREFIX"] = wineprefix_path(kit)
        try:
            subprocess.run([wineserver, "-k"], env=env, timeout=15, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            pass


# ----- VR defaults helpers -----
def _set_section_ini_keys(ini_path, section_name, updates, defaults_if_missing=None):
    """Update keys inside [section_name] (preserving other sections and line endings). Returns True iff changed."""
    existed = os.path.isfile(ini_path)
    if existed:
        with open(ini_path, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8", errors="replace")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.splitlines()
        trailing = newline if text.endswith(("\r\n", "\n")) else ""
    else:
        newline = "\n"
        lines = [f"[{section_name}]"]
        trailing = newline

    effective = dict(updates)
    if not existed and defaults_if_missing:
        for k, v in defaults_if_missing.items():
            effective.setdefault(k, v)

    in_section = False
    section_idx = -1
    section_end = len(lines)
    seen = set()
    changed = not existed
    low_target = section_name.lower()

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_section:
                section_end = i
                in_section = False
            if stripped[1:-1].strip().lower() == low_target:
                in_section = True
                section_idx = i
            continue
        if in_section and stripped and not stripped.startswith((";", "#")) and "=" in stripped:
            key, val = stripped.split("=", 1)
            k_low = key.strip().lower()
            for want_key, want_val in effective.items():
                if k_low == want_key.lower():
                    seen.add(want_key)
                    if val.strip() != want_val or key.strip() != want_key:
                        lines[i] = f"{want_key}={want_val}"
                        changed = True
                    break

    missing = [(k, v) for k, v in effective.items() if k not in seen]
    if missing:
        changed = True
        insert_lines = [f"{k}={v}" for k, v in missing]
        if section_idx >= 0:
            for offset, item in enumerate(insert_lines):
                lines.insert(section_end + offset, item)
        else:
            if lines and lines[-1].strip():
                lines.append("")
            lines.append(f"[{section_name}]")
            lines.extend(insert_lines)

    if not changed:
        return False
    parent = os.path.dirname(ini_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    out_text = newline.join(lines) + trailing
    with open(ini_path, "wb") as handle:
        handle.write(out_text.encode("utf-8"))
    return True


def configure_vr_settings_ini(settings_path, scale=DEFAULT_VR_EYE_SCALE):
    """Populate Steam Frame VR panel and eye-scale defaults in vr-settings.ini without overwriting user changes."""
    scale_str = str(scale)
    defaults = {
        "ui_dist": "1.5",
        "ui_size": "70",
        "ui_down": "10",
        "ui_yaw": "0",
        "lying": "0",
        "labelscale": "0.7",
        "cursorscale": "1",
        "level": "0",
        "follow": "1",
        "scale": scale_str,
        "menu_width": "2560",
        "menu_height": "1080",
        "zoom": "1",
    }
    present = set()
    if os.path.isfile(settings_path):
        with open(settings_path, "rb") as handle:
            text = handle.read().decode("utf-8", errors="replace")
        in_vr = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                in_vr = stripped[1:-1].strip().lower() == "vr"
                continue
            if in_vr and stripped and not stripped.startswith((";", "#")) and "=" in stripped:
                k = stripped.split("=", 1)[0].strip().lower()
                present.add(k)
    missing = {k: v for k, v in defaults.items() if k.lower() not in present}
    if not missing and os.path.isfile(settings_path):
        return False
    return _set_section_ini_keys(settings_path, "vr", missing)


def configure_vr_nameplate_ini(ini_path, overwrite=False):
    """Ensure readable VR nameplate font sizes in Ashita/config/nameplate/defaults.ini."""
    targets = {
        "FontSizeInPx": "36.000000",
        "DamageFontSizeInPx": "32.000000",
    }
    defaults = {
        "HideStars": "0",
        "NameMode": "0",
    }
    if overwrite or not os.path.isfile(ini_path):
        return _set_section_ini_keys(ini_path, "Settings", targets, defaults_if_missing=defaults)
    present = set()
    with open(ini_path, "rb") as handle:
        text = handle.read().decode("utf-8", errors="replace")
    in_settings = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_settings = stripped[1:-1].strip().lower() == "settings"
            continue
        if in_settings and stripped and not stripped.startswith((";", "#")) and "=" in stripped:
            present.add(stripped.split("=", 1)[0].strip().lower())
    missing = {k: v for k, v in targets.items() if k.lower() not in present}
    if not missing:
        return False
    return _set_section_ini_keys(ini_path, "Settings", missing)


def configure_vr_script(script_path):
    """Ensure /drawdistance setw 3 and /drawdistance setm 3 exist in Ashita/scripts/xiforever.txt."""
    if not os.path.isfile(script_path):
        return False
    with open(script_path, "rb") as handle:
        raw = handle.read()
    text = raw.decode("utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    lower_set = {line.strip().lower() for line in lines}
    needed = []
    if "/drawdistance setw 3" not in lower_set:
        needed.append("/drawdistance setw 3")
    if "/drawdistance setm 3" not in lower_set:
        needed.append("/drawdistance setm 3")
    if not needed:
        return False
    trailing = newline if text.endswith(("\r\n", "\n")) else ""
    lines.append("/wait 1")
    lines.extend(needed)
    out_text = newline.join(lines) + (trailing or newline)
    with open(script_path, "wb") as handle:
        handle.write(out_text.encode("utf-8"))
    return True


# ----- local prebuilt server package lookup -----
def local_server_package(kit, arch=None):
    """Return the newest xi-forever-offline-server-*-linux-<arch>.tar.gz in downloads/server or kit root."""
    if arch is None:
        arch = "arm64" if is_arm64() else "x64"
    pat = re.compile(rf"^xi-forever-offline-server-.+-linux-{re.escape(arch)}\.tar\.gz$")
    candidates = []
    for folder in (os.path.join(kit, "downloads", "server"), kit):
        try:
            names = sorted(os.listdir(folder), reverse=True)
        except OSError:
            continue
        for name in names:
            if not pat.match(name):
                continue
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            try:
                if tarfile.is_tarfile(path):
                    candidates.append(path)
            except OSError:
                continue
    return candidates[0] if candidates else None


# ----- native ARM64 xi-on-anything VR client -----
NATIVE_CLIENT_KEY = "steam_frame_client"
NATIVE_CLIENT_VALUE = "xionanything"
NATIVE_CLIENT_DIR = "xi-on-anything"
_NATIVE_PROC = None


def native_vr_exe(kit):
    """Return path to bundled native ARM64 host64 binary."""
    return os.path.join(kit, NATIVE_CLIENT_DIR, "host64")


def native_vr_installed(kit):
    """True when native ARM64 xi-on-anything host64 is installed in the kit."""
    return os.path.isfile(native_vr_exe(kit))


def use_native_vr_client(kit, cfg=None, env=None):
    """True when Steam Frame should launch native xi-on-anything (default when installed)."""
    env = os.environ if env is None else env
    choice = (env.get("XIFO_STEAM_FRAME_CLIENT") or (cfg or {}).get(NATIVE_CLIENT_KEY) or "").strip().lower()
    if choice == "proton":
        return False
    return native_vr_installed(kit)


def native_vr_data_dir(kit):
    """Return the data directory used by native xi-on-anything host64."""
    return os.path.join(kit, NATIVE_CLIENT_DIR, "data")


_SKIP_NATIVE_ADDONS = {"xiris", "chatfix", "discordpresence"}
_DEFAULT_NATIVE_ADDONS = ("ximenu", "vrmenu", "Gambits", "servermenu", "squadpass", "hcicons", "drawdistance", "allmaps")

_NATIVE_AUTOLOGIN_LUA = """--[[
Native ARM64 64-bit safe autologin for xi-on-anything host64.
Uses ashita.memory.read_uint32 / write_int32 directly against 32-bit guest
addresses instead of FFI pointer casts, avoiding 64-bit host pointer truncation.
--]]

addon.name    = 'autologin';
addon.author  = 'xi-forever-offline';
addon.version = '1.2-native';
addon.desc    = 'Automatically logs into a desired character slot on ARM64 host64.';

require 'common';

local autologin = T{
    enabled = false,
    slot = 0,
    ptrs = T{
        license   = 0,
        lobby     = 0,
        select    = 0,
        selectidx = 0,
        yesno     = 0,
    },
};

local function get_menu_addr(ptr)
    if (ptr == nil or ptr == 0) then return nil; end
    local p1 = ashita.memory.read_uint32(ptr);
    if (p1 == nil or p1 == 0) then return nil; end
    local p2 = ashita.memory.read_uint32(p1);
    if (p2 == nil or p2 == 0) then return nil; end
    return p2;
end

local function get_menu_name()
    local ptr = AshitaCore:GetPointerManager():Get('menu');
    if (ptr == nil or ptr == 0) then return nil; end
    ptr = ashita.memory.read_uint32(ptr);
    if (ptr == nil or ptr == 0) then return nil; end
    ptr = ashita.memory.read_uint32(ptr);
    if (ptr == nil or ptr == 0) then return nil; end
    ptr = ashita.memory.read_uint32(ptr + 0x04);
    if (ptr == nil or ptr == 0) then return nil; end
    return ashita.memory.read_string(ptr + 0x46, 16);
end

local function step_login()
    if (not autologin.enabled) then return; end
    local name = get_menu_name();
    if (name == nil) then return; end
    name = name:trim();

    if (name == 'menu    ptc8lice') then
        local addr = get_menu_addr(autologin.ptrs.license);
        if (addr ~= nil) then
            ashita.memory.write_int32(addr + 0x18, 0);
            ashita.memory.write_int32(addr + 0x1C, 1);
        end
    elseif (name == 'menu    loby2win') then
        local addr = get_menu_addr(autologin.ptrs.lobby);
        if (addr ~= nil) then
            ashita.memory.write_int32(addr + 0x18, 0);
            ashita.memory.write_int32(addr + 0x1C, 1);
        end
    elseif (name == 'menu    dbnamese') then
        local addr = get_menu_addr(autologin.ptrs.select);
        if (addr ~= nil) then
            local idx_ptr = ashita.memory.read_uint32(autologin.ptrs.selectidx);
            if (idx_ptr ~= nil and idx_ptr ~= 0) then
                ashita.memory.write_uint32(idx_ptr, autologin.slot);
            end
            ashita.memory.write_int32(addr + 0x14, autologin.slot);
            ashita.memory.write_int32(addr + 0x18, autologin.slot);
            ashita.memory.write_int32(addr + 0x1C, 1);
        end
    elseif (name == 'menu    ptc6yesn') then
        local addr = get_menu_addr(autologin.ptrs.yesno);
        if (addr ~= nil) then
            ashita.memory.write_int32(addr + 0x14, 0);
            ashita.memory.write_int32(addr + 0x30, 1);
            autologin.enabled = false;
        end
    end
end

local function enable_slot(slot_str)
    local s = tonumber(slot_str) or 0;
    if (s < 0 or s > 16) then s = 0; end
    autologin.slot = math.floor(s);
    autologin.enabled = true;
end

ashita.events.register('load', 'load_cb', function (e)
    autologin.ptrs.license   = ashita.memory.find('FFXiMain.dll', 0, '895E1C895E14896E1889??????????EB??89??????????68', 0x0B, 0);
    autologin.ptrs.lobby     = ashita.memory.find('FFXiMain.dll', 0, '89412C8B15????????897C2410894230A1', 0x05, 0);
    autologin.ptrs.select    = ashita.memory.find('FFXiMain.dll', 0, '89412C8B15????????897C2410894230A1', 0x11, 0);
    autologin.ptrs.selectidx = ashita.memory.find('FFXiMain.dll', 0, 'A1????????8B5108406689424C8B4908668B414C50E8', 0x01, 0);
    autologin.ptrs.yesno     = ashita.memory.find('FFXiMain.dll', 0, '895E1C895E14896E1889??????????EB??89??????????68', 0x47, 0);

    if (e ~= nil) then
        local args = e:args();
        if (#args >= 4 and args[4]:isdigit()) then
            enable_slot(args[4]);
        end
    end
end);

ashita.events.register('command', 'command_cb', function (e)
    local args = e.command:args();
    if (#args == 0 or not args[1]:any('/autologin')) then
        return;
    end
    e.blocked = true;
    if (#args >= 2 and args[2]:isdigit()) then
        enable_slot(args[2]);
    else
        enable_slot(0);
    end
end);

ashita.events.register('d3d_present', 'present_cb', step_login);

ashita.events.register('unload', 'unload_cb', function ()
    autologin.enabled = false;
end);
"""


def _parse_xiforever_script(script_path):
    """Parse enabled /addon load names and safe startup lines from Ashita/scripts/xiforever.txt."""
    addons = []
    script_lines = []
    if not script_path or not os.path.isfile(script_path):
        return addons, script_lines
    with open(script_path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            low = line.lower()
            if low.startswith("/addon load "):
                parts = line.split()
                if len(parts) >= 3:
                    name = parts[2].strip()
                    if name and name.lower() not in _SKIP_NATIVE_ADDONS:
                        addons.append(name)
                        if name.lower() == "autologin":
                            slot = parts[3].strip() if len(parts) >= 4 and parts[3].strip().isdigit() else "0"
                            script_lines.append(f"/autologin {slot}")
                continue
            if low.startswith("/load "):
                continue  # 32-bit Windows plugin DLLs cannot load in native ARM64 host64
            if low.startswith(("/bind ", "/ambient ", "/drawdistance ", "/wait ")):
                script_lines.append(line)
    return addons, script_lines


def _write_native_addons_cfg(cfg_path, enabled_addons, installed_addons_dir):
    """Write data/addons.cfg enabling addons from xiforever.txt while preserving existing overrides."""
    existing = {}
    order = []
    if os.path.isfile(cfg_path):
        with open(cfg_path, encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().lower()
                if k:
                    if k.lower() not in {x.lower() for x in order}:
                        order.append(k)
                    existing[k.lower()] = (k, v)

    available = {}
    if installed_addons_dir and os.path.isdir(installed_addons_dir):
        for entry in os.listdir(installed_addons_dir):
            full = os.path.join(installed_addons_dir, entry)
            if os.path.isdir(full) and os.path.isfile(os.path.join(full, f"{entry}.lua")):
                available[entry.lower()] = entry

    for name in list(enabled_addons) + list(_DEFAULT_NATIVE_ADDONS):
        low = name.lower()
        if low in _SKIP_NATIVE_ADDONS or low not in available:
            continue
        canon = available[low]
        if low not in existing:
            existing[low] = (canon, "on")
            order.append(canon)

    lines = ["# Managed for native ARM64 xi-on-anything (Steam Frame)."]
    for name in order:
        canon, val = existing[name.lower()]
        lines.append(f"{canon} = {val}")
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def prepare_native_vr_client(kit, cfg=None, ashita_dir=None, log=print):
    """Sync vr-settings.ini, Ashita addons/config, addons.cfg, and default.txt for native host64."""
    data_dir = native_vr_data_dir(kit)
    os.makedirs(data_dir, exist_ok=True)
    vr_ini = os.path.join(data_dir, "vr-settings.ini")
    configure_vr_settings_ini(vr_ini)

    enabled_addons = []
    script_lines = []
    if ashita_dir and os.path.isdir(ashita_dir):
        src_addons = os.path.join(ashita_dir, "addons")
        dst_addons = os.path.join(data_dir, "ashita", "addons")
        if os.path.isdir(src_addons):
            os.makedirs(dst_addons, exist_ok=True)
            for name in os.listdir(src_addons):
                if name.lower() in ("xiris",):
                    continue
                src = os.path.join(src_addons, name)
                dst = os.path.join(dst_addons, name)
                if not os.path.isdir(src):
                    continue
                if name.lower() == "ximenu" or not os.path.exists(dst):
                    shutil.copytree(src, dst, dirs_exist_ok=True)

        src_cfg = os.path.join(ashita_dir, "config")
        dst_cfg = os.path.join(data_dir, "ashita", "config")
        if os.path.isdir(src_cfg):
            shutil.copytree(src_cfg, dst_cfg, dirs_exist_ok=True)

        xif_script = os.path.join(ashita_dir, "scripts", "xiforever.txt")
        enabled_addons, script_lines = _parse_xiforever_script(xif_script)
        autologin_dir = os.path.join(dst_addons, "autologin")
        if os.path.isdir(autologin_dir) or any(a.lower() == "autologin" for a in enabled_addons):
            os.makedirs(autologin_dir, exist_ok=True)
            with open(os.path.join(autologin_dir, "autologin.lua"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(_NATIVE_AUTOLOGIN_LUA)

        # Sync native VR settings menu / dock / ray pointer addon on every launch
        vrmenu_src = os.path.join(kit, "addons-src", "vrmenu", "vrmenu.lua")
        if not os.path.isfile(vrmenu_src):
            vrmenu_src = os.path.join(ashita_dir, "addons", "vrmenu", "vrmenu.lua")
        if os.path.isfile(vrmenu_src):
            vrmenu_dst_dir = os.path.join(dst_addons, "vrmenu")
            os.makedirs(vrmenu_dst_dir, exist_ok=True)
            shutil.copy2(vrmenu_src, os.path.join(vrmenu_dst_dir, "vrmenu.lua"))
            if not any(a.lower() == "vrmenu" for a in enabled_addons):
                enabled_addons.append("vrmenu")
        dst_scripts = os.path.join(data_dir, "ashita", "scripts")
        os.makedirs(dst_scripts, exist_ok=True)
        default_txt = os.path.join(dst_scripts, "default.txt")
        with open(default_txt, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# Generated from Ashita/scripts/xiforever.txt for native xi-on-anything\n")
            for sline in script_lines:
                handle.write(sline + "\n")

        _write_native_addons_cfg(os.path.join(data_dir, "addons.cfg"), enabled_addons, dst_addons)

    log(f"Prepared native xi-on-anything VR data dir: {data_dir} ({len(enabled_addons)} addon(s) enabled)")
    return data_dir


def _native_vr_game_dir(kit, cfg=None):
    cfg = cfg or {}
    for raw in (
        cfg.get("ffxi_client_dir"),
        cfg.get("game_dir"),
        os.path.join(kit, "Game", "SquareEnix"),
        os.path.join(os.path.dirname(kit), "SquareEnix"),
    ):
        if not raw:
            continue
        sub = os.path.join(raw, "FINAL FANTASY XI")
        if os.path.isdir(sub):
            return sub
        if os.path.isdir(raw):
            return raw
    return os.path.join(os.path.dirname(kit), "SquareEnix", "FINAL FANTASY XI")


def start_native_vr_game(kit, cfg, ashita_dir, boot=None, log_file=None, popen=subprocess.Popen, env=None):
    """Launch native ARM64 xi-on-anything host64 in OpenXR VR mode."""
    global _NATIVE_PROC
    exe = native_vr_exe(kit)
    if not os.path.isfile(exe):
        raise RuntimeError(f"Native xi-on-anything host64 not found: {exe}")
    data_dir = prepare_native_vr_client(kit, cfg=cfg, ashita_dir=ashita_dir)
    game_dir = _native_vr_game_dir(kit, cfg)
    server = (cfg or {}).get("server_host") or "127.0.0.1"
    cmd = [
        exe,
        "--vr",
        "--game", game_dir,
        "--data-dir", data_dir,
        "--server", server,
    ]
    game_user = (cfg or {}).get("game_user") or ""
    game_pass = (cfg or {}).get("game_pass") or ""
    if game_user:
        cmd.extend(["--user", game_user])
    for dats_dir in ((cfg or {}).get("era_dats_dir"), os.path.join(kit, "Era-DATs")):
        if dats_dir and os.path.isdir(dats_dir):
            cmd.extend(["--dats", dats_dir])
            break
    reg_file = os.path.join(kit, NATIVE_CLIENT_DIR, "assets", "ffxi.reg")
    if os.path.isfile(reg_file):
        cmd.extend(["--reg", reg_file])
    run_env = dict(os.environ if env is None else env)
    if run_env.get("XIFO_VR_FAKE") == "1":
        cmd.append("--vr-fake")
    if game_pass:
        run_env["FFXI_PASSWORD"] = game_pass

    lib_dir = os.path.join(kit, NATIVE_CLIENT_DIR, "lib")
    if os.path.isdir(lib_dir):
        prev_ld = run_env.get("LD_LIBRARY_PATH", "")
        run_env["LD_LIBRARY_PATH"] = f"{lib_dir}:{prev_ld}" if prev_ld else lib_dir
    run_env["FFXI_VR"] = "1"

    try:
        start_vr_keyboard(kit, cfg, log_file, popen=popen)
    except Exception:
        pass

    _NATIVE_PROC = popen(
        cmd,
        cwd=os.path.join(kit, NATIVE_CLIENT_DIR),
        env=run_env,
        stdout=log_file,
        stderr=subprocess.STDOUT if log_file else None,
    )
    return _NATIVE_PROC


def stop_native_vr_game():
    """Terminate the native xi-on-anything VR process if running."""
    global _NATIVE_PROC
    if _NATIVE_PROC is None:
        return
    try:
        if _NATIVE_PROC.poll() is None:
            _NATIVE_PROC.terminate()
            _NATIVE_PROC.wait(timeout=10)
    except Exception:
        try:
            _NATIVE_PROC.kill()
        except Exception:
            pass
    finally:
        _NATIVE_PROC = None
