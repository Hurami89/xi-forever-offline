#!/usr/bin/env python3
"""The XIFO Server app's Performance card: what the server's programs use, and what the phone lets Termux read.

  xifo_perf.py        {"ok", "cores", "server": {cpu, ram_mb, up_seconds, programs: [{name, cpu, ram_mb}]},
                       "phone": {ram_total_mb, ram_free_mb, freq: [{min,max,now}], temps: [{name, c}], gpu_busy,
                                 disk_free_gb, disk_total_gb}}

The server's programs are sampled for one second (CPU % is of the whole phone: all its cores). Android hides much of the
rest from apps (whole-phone CPU use since Android 8; often the temperatures and the GPU): what can't be read is left out.
Standard library only.
"""
import json
import os
import time

PROGRAMS = (("xi_map", "Map server"), ("xi_world", "World server"), ("xi_connect", "Login server"),
            ("xi_search", "Search server"), ("xi_profile", "Chat server"), ("mariadbd", "Database"))
HELPERS = (("xifo_coop.py", "Open world"), ("launcher_bridge6.py", "IPv6 bridge"), ("xifo-backup", "Backups"))
STARTED = "/root/xifo-state/started-at"
GPU_BUSY = ("/sys/class/misc/mali0/device/utilization", "/sys/devices/platform/1f000000.mali/utilization",
            "/sys/kernel/gpu/gpu_busy", "/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage")
TEMP_KINDS = (("big", "CPU (big)"), ("mid", "CPU (mid)"), ("little", "CPU (little)"), ("cpu", "CPU"), ("g3d", "GPU"),
              ("gpu", "GPU"), ("tpu", "TPU"), ("skin", "Phone body"), ("battery", "Battery"), ("soc", "Chip"))


def read(path):
    try:
        with open(path) as handle:
            return handle.read()
    except OSError:
        return None


def snapshot():
    """pid -> (label, cpu ticks, rss kB) for the server's programs (Termux's own processes: readable)."""
    found = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        comm = (read(f"/proc/{pid}/comm") or "").strip()
        label = next((name for prog, name in PROGRAMS if comm == prog), None)
        if label is None:
            cmd = (read(f"/proc/{pid}/cmdline") or "").replace("\0", " ")
            label = next((name for part, name in HELPERS if part in cmd), None)
        if label is None:
            continue
        stat = read(f"/proc/{pid}/stat")
        if not stat:
            continue
        fields = stat[stat.rfind(")") + 2:].split()
        ticks = int(fields[11]) + int(fields[12])          # utime + stime
        rss = 0
        for line in (read(f"/proc/{pid}/status") or "").splitlines():
            if line.startswith("VmRSS:"):
                rss = int(line.split()[1])
        found[pid] = (label, ticks, rss)
    return found


def server(cores):
    before, t0 = snapshot(), time.time()
    time.sleep(1.0)
    after, t1 = snapshot(), time.time()
    hz = os.sysconf("SC_CLK_TCK")
    groups = {}
    for pid, (label, ticks, rss) in after.items():
        used = max(0, ticks - before[pid][1]) if pid in before else 0
        g = groups.setdefault(label, [0.0, 0])
        g[0] += used / hz / (t1 - t0) / cores * 100
        g[1] += rss
    order = [name for _p, name in PROGRAMS + HELPERS]
    programs = [{"name": name, "cpu": round(groups[name][0], 1), "ram_mb": round(groups[name][1] / 1024)}
                for name in order if name in groups]
    out = {"cpu": round(sum(p["cpu"] for p in programs), 1), "ram_mb": sum(p["ram_mb"] for p in programs),
           "programs": programs, "running": any(p["name"] == "Map server" for p in programs)}
    try:
        started = float((read(STARTED) or "").strip())
        if out["running"]:
            out["up_seconds"] = int(time.time() - started)
    except ValueError:
        pass
    return out


def phone(cores):
    out = {}
    mem = {}
    for line in (read("/proc/meminfo") or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            mem[parts[0].rstrip(":")] = int(parts[1])
    if mem.get("MemTotal") and "MemAvailable" in mem:
        out["ram_total_mb"], out["ram_free_mb"] = mem["MemTotal"] // 1024, mem["MemAvailable"] // 1024
    freq = []
    for n in range(cores):
        base = f"/sys/devices/system/cpu/cpu{n}/cpufreq/"
        now, top = read(base + "scaling_cur_freq"), read(base + "cpuinfo_max_freq")
        if now and now.strip().isdigit():
            freq.append({"core": n, "mhz": int(now) // 1000, "max_mhz": int(top) // 1000 if top and top.strip().isdigit() else 0})
    if freq:
        out["freq"] = freq
    temps, seen = [], set()
    try:
        zones = sorted(os.listdir("/sys/class/thermal"))
    except OSError:
        zones = []
    for zone in zones:
        if not zone.startswith("thermal_zone"):
            continue
        kind = (read(f"/sys/class/thermal/{zone}/type") or "").strip()
        raw = (read(f"/sys/class/thermal/{zone}/temp") or "").strip()
        if not raw.lstrip("-").isdigit():
            continue
        name = next((label for key, label in TEMP_KINDS if key in kind.lower()), None)
        value = int(raw) / 1000 if abs(int(raw)) > 1000 else float(raw)
        if name and name not in seen and -20 < value < 130:
            seen.add(name)
            temps.append({"name": name, "c": round(value, 1)})
    if temps:
        out["temps"] = temps
    for path in GPU_BUSY:
        raw = (read(path) or "").strip().split()
        if raw and raw[0].rstrip("%").isdigit():
            out["gpu_busy"] = int(raw[0].rstrip("%"))
            break
    try:
        disk = os.statvfs("/root")
        out["disk_free_gb"] = round(disk.f_bavail * disk.f_frsize / 1e9, 1)
        out["disk_total_gb"] = round(disk.f_blocks * disk.f_frsize / 1e9, 1)
    except OSError:
        pass
    return out


def main():
    cores = os.cpu_count() or 1
    print(json.dumps({"ok": True, "cores": cores, "server": server(cores), "phone": phone(cores)}))


if __name__ == "__main__":
    main()
