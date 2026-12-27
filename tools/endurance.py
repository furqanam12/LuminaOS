#!/usr/bin/env python3
"""LuminaOS endurance runner (Master Plan sections 45 and 53).

Monitors the 11 signals over 2 h / 8 h / 24 h / 72 h milestones. A short
--duration run is an inconclusive smoke test, never a "passed" endurance gate.
Reads /proc directly so measurements are independent of the API being tested.
"""
import argparse
import json
import logging
import os
import platform
import sys
import time

logger = logging.getLogger("lumina.endurance")

MILESTONES = (("2h", 2 * 3600), ("8h", 8 * 3600), ("24h", 24 * 3600), ("72h", 72 * 3600))
SIGNALS = (
    "cpu_percent", "memory_bytes", "process_count", "fd_count",
    "tmp_storage_bytes", "log_volume_bytes", "background_network_bps",
    "rendering_responsiveness", "application_recovery", "timer_duplication",
    "service_restart_frequency",
)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _proc_stat_cpu(text):
    for line in (text or "").splitlines():
        p = line.split()
        if p and p[0] == "cpu" and len(p) >= 5:
            vals = [float(x) for x in p[1:]]
            return sum(vals) - vals[3] - (vals[4] if len(vals) > 4 else 0), sum(vals)
    return None, None


def _dir_size(path):
    total = 0
    for dp, _dn, fn in os.walk(path):
        for name in fn:
            try:
                total += os.path.getsize(os.path.join(dp, name))
            except OSError:
                pass
    return total


def sample(proc_root="/proc", previous=None, home=None):
    """Collect one honest sample from /proc (Linux) or report unavailable."""
    home = home or os.path.expanduser("~")
    stat = _read(os.path.join(proc_root, "stat"))
    if stat is None:
        return None
    busy, total = _proc_stat_cpu(stat)
    mem_total = mem_avail = None
    for line in (_read(os.path.join(proc_root, "meminfo")) or "").splitlines():
        if line.startswith("MemTotal:"):
            mem_total = int(line.split()[1]) * 1024
        elif line.startswith("MemAvailable:"):
            mem_avail = int(line.split()[1]) * 1024
    procs = len([d for d in os.listdir(proc_root) if d.isdigit()]) if os.path.isdir(proc_root) else 0
    fds = 0
    try:
        with open(os.path.join(proc_root, "sys", "fs", "file-nr")) as f:
            fds = int(f.read().split()[0])
    except Exception as exc:
        logger.debug("could not read file-nr under %s: %s", proc_root, exc)
    rx = tx = 0
    for line in (_read(os.path.join(proc_root, "net", "dev")) or "").splitlines()[2:]:
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        if name.strip() == "lo":
            continue
        p = rest.split()
        if len(p) >= 9:
            rx += int(p[0]); tx += int(p[8])
    log_paths = [os.path.join(home, ".cache", "lumina-shell.log"),
                 os.path.join(home, ".cache", "lumina-shell-crash.log"),
                 os.path.join(home, ".cache", "lumina", "audit.log")]
    log_bytes = sum(os.path.getsize(p) for p in log_paths if os.path.isfile(p))
    tmp_bytes = _dir_size("/tmp") if os.path.isdir("/tmp") else 0
    cpu_pct = None
    if previous and previous["_cpu_total"] is not None and total is not None:
        dt = total - previous["_cpu_total"]
        db = busy - previous["_cpu_busy"]
        if dt and dt > 0 and db >= 0:
            cpu_pct = round(100.0 * db / dt, 2)
    net_bps = None
    if previous and previous["_net_total"] is not None:
        net_bps = max(0, (rx + tx) - previous["_net_total"])
    return {
        "t": round(time.time(), 2),
        "cpu_percent": cpu_pct,
        "memory_bytes": (mem_total - mem_avail) if (mem_total and mem_avail is not None) else None,
        "process_count": procs,
        "fd_count": fds,
        "tmp_storage_bytes": tmp_bytes,
        "log_volume_bytes": log_bytes,
        "background_network_bps": net_bps,
        "rendering_responsiveness": None,
        "application_recovery": None,
        "timer_duplication": None,
        "service_restart_frequency": None,
        "_cpu_busy": busy, "_cpu_total": total, "_net_total": rx + tx,
    }


def analyze(samples, elapsed, proc_root="/proc"):
    public = [{k: v for k, v in s.items() if not k.startswith("_")} for s in samples]
    n = len(public)
    mem = [s["memory_bytes"] for s in public if s.get("memory_bytes") is not None]
    cpu = [s["cpu_percent"] for s in public if s.get("cpu_percent") is not None]
    fds = [s["fd_count"] for s in public if s.get("fd_count") is not None]
    growth = (mem[-1] - mem[0]) if len(mem) >= 2 else None
    fd_growth = (fds[-1] - fds[0]) if len(fds) >= 2 else None
    reached = [name for name, secs in MILESTONES if elapsed >= secs]
    if n == 0 or not os.path.isdir(proc_root):
        verdict = "pending-linux-runtime"
        note = "Endurance measurements require a booted Linux system with /proc."
    elif elapsed < MILESTONES[0][1]:
        verdict = "inconclusive"
        note = ("Short smoke run (%.1f s) — cannot certify endurance. Memory growth in caches is "
                "not necessarily a leak; run at least 2 h for the first milestone." % elapsed)
    else:
        verdict = "observed"  # never "passed" automatically: requires human review of trends
        note = ("Observed for %.1f h; review sustained memory/FD growth and responsiveness "
                "before accepting this run as an endurance pass." % (elapsed / 3600.0))
    return {
        "ok": n > 0,
        "format": "lumina-endurance-report",
        "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "platform": platform.platform(),
        "procRoot": proc_root,
        "signals": list(SIGNALS),
        "milestones": [{"name": name, "seconds": secs, "reached": name in reached}
                       for name, secs in MILESTONES],
        "durationSeconds": round(elapsed, 2),
        "sampleCount": n,
        "summary": {
            "cpuMedian": sorted(cpu)[len(cpu) // 2] if cpu else None,
            "cpuMax": max(cpu) if cpu else None,
            "memoryStart": mem[0] if mem else None,
            "memoryEnd": mem[-1] if mem else None,
            "memoryGrowthBytes": growth,
            "fdStart": fds[0] if fds else None,
            "fdEnd": fds[-1] if fds else None,
            "fdGrowth": fd_growth,
        },
        "verdict": verdict,
        "note": note,
        "samples": public,
    }


def _self_test():
    import tempfile
    checks = 0

    def check(cond, msg):
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1

    busy, total = _proc_stat_cpu("cpu  100 0 50 800 50 0 0 0 0 0\n")
    check(busy == 150.0 and total == 1000.0, "proc stat busy/total")
    check(_proc_stat_cpu("garbage\n") == (None, None), "proc stat garbage")
    with tempfile.TemporaryDirectory(prefix="lumina-endurance-") as tmp:
        proc = os.path.join(tmp, "proc")
        home = os.path.join(tmp, "home")
        os.makedirs(os.path.join(proc, "net"))
        os.makedirs(os.path.join(proc, "sys", "fs"))
        os.makedirs(os.path.join(proc, "1"))
        os.makedirs(os.path.join(proc, "42"))
        os.makedirs(os.path.join(home, ".cache", "lumina"))
        with open(os.path.join(proc, "stat"), "w") as f:
            f.write("cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 50 0 25 400 25 0 0 0 0 0\n")
        with open(os.path.join(proc, "meminfo"), "w") as f:
            f.write("MemTotal:       16000000 kB\nMemAvailable:    8000000 kB\n")
        with open(os.path.join(proc, "net", "dev"), "w") as f:
            f.write("Inter-|   Receive\n face |bytes\n    lo: 999 1 0 0 0 0 0 0 999 1 0 0 0 0 0 0\n"
                    "  eth0: 1000 10 0 0 0 0 0 0 2000 20 0 0 0 0 0 0\n")
        with open(os.path.join(proc, "sys", "fs", "file-nr"), "w") as f:
            f.write("1234\t0\t0\n")
        with open(os.path.join(home, ".cache", "lumina-shell.log"), "w") as f:
            f.write("0123456789")
        with open(os.path.join(home, ".cache", "lumina", "audit.log"), "w") as f:
            f.write("abcde")
        first = sample(proc, None, home)
        check(first is not None, "sample returns data")
        check(first["cpu_percent"] is None, "first cpu sample unknown")
        check(first["memory_bytes"] == 8000000 * 1024, "memory bytes")
        check(first["process_count"] == 2, "process count")
        check(first["fd_count"] == 1234, "fd count")
        check(first["log_volume_bytes"] == 15, "log volume")
        check(first["background_network_bps"] is None, "first network unknown")
        with open(os.path.join(proc, "stat"), "w") as f:
            f.write("cpu  130 0 50 870 50 0 0 0 0 0\ncpu0 65 0 25 435 25 0 0 0 0 0\n")
        with open(os.path.join(proc, "net", "dev"), "w") as f:
            f.write("Inter-|   Receive\n face |bytes\n    lo: 999 1 0 0 0 0 0 0 999 1 0 0 0 0 0 0\n"
                    "  eth0: 1500 10 0 0 0 0 0 0 2500 20 0 0 0 0 0 0\n")
        second = sample(proc, first, home)
        check(second["cpu_percent"] == 30.0, "cpu delta percent")
        check(second["background_network_bps"] == 1000, "network delta")
        short = analyze([first, second], 3.0, proc_root=proc)
        check(short["verdict"] == "inconclusive", "short run inconclusive")
        check(short["ok"] is True and short["sampleCount"] == 2, "short run summary")
        check(short["summary"]["memoryGrowthBytes"] == 0, "memory growth")
        check(short["summary"]["fdGrowth"] == 0, "fd growth")
        long_run = analyze([first, second], 7200, proc_root=proc)
        check(long_run["verdict"] == "observed", "2h run observed")
        check(long_run["milestones"][0]["reached"] is True, "2h milestone reached")
        check(long_run["milestones"][1]["reached"] is False, "8h milestone not reached")
        pending = analyze([], 3.0, proc_root=os.path.join(tmp, "missing"))
        check(pending["verdict"] == "pending-linux-runtime" and pending["ok"] is False, "missing proc pending")
        check(_dir_size(os.path.join(home, ".cache")) == 15, "dir size")
    print("Endurance self-test: %d checks passed" % checks)
    return 0


def main():
    ap = argparse.ArgumentParser(description="LuminaOS endurance monitor")
    ap.add_argument("--duration", type=float, default=7200, help="Total seconds (default 7200 = 2h; short runs are inconclusive)")
    ap.add_argument("--interval", type=float, default=30, help="Seconds between samples")
    ap.add_argument("--proc", default="/proc")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--self-test", action="store_true", help="Run built-in checks against a fake /proc tree and exit")
    args = ap.parse_args()
    if args.self_test:
        return _self_test()
    start = time.time()
    samples = []
    previous = None
    try:
        while True:
            s = sample(args.proc, previous)
            if s is not None:
                previous = s
                samples.append(s)
            elapsed = time.time() - start
            if elapsed >= args.duration:
                break
            time.sleep(max(0.1, min(args.interval, args.duration - elapsed)))
    except KeyboardInterrupt:
        pass
    r = analyze(samples, time.time() - start, args.proc)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=1)
        print("Endurance report written:", args.json_out)
    print("Duration: %.1fs, samples: %d, verdict: %s" % (r["durationSeconds"], r["sampleCount"], r["verdict"]))
    print(r["note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
