"""LuminaBench — internal benchmark suite (Master Plan sections 13-15).

Thirteen benchmark families, five comparison configurations, independent
measurement from /proc (not only the API being measured), honest statistics
(median, p95, IQR, stdev) and a variability rule: a difference smaller than the
observed run-to-run variability is reported as "inconclusive", never as an
improvement.  Benchmarks that need a reboot, physical laptop or desktop session
are reported as "pending" with the reason — never fabricated.

Pure stdlib; works on Windows for the parts that do not need /proc.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import statistics
import sys
import tempfile
import time

FAMILIES = [
    {"id": "boot", "name": "BootBench", "measures": "Boot to usable desktop", "requires": "reboot"},
    {"id": "login", "name": "LoginBench", "measures": "Authentication to responsive session", "requires": "desktop-session"},
    {"id": "idle", "name": "IdleBench", "measures": "CPU, wakeups, disk and network activity while idle", "requires": "live"},
    {"id": "memory", "name": "MemoryBench", "measures": "Memory consumption, PSS and wallpaper buffers", "requires": "live"},
    {"id": "launch", "name": "LaunchBench", "measures": "Cold and warm application initialization", "requires": "desktop-session"},
    {"id": "frame", "name": "FrameBench", "measures": "Frame consistency and presentation", "requires": "desktop-session"},
    {"id": "file", "name": "FileBench", "measures": "Folder loading, copying and searching", "requires": "live"},
    {"id": "search", "name": "SearchBench", "measures": "Indexing and query response", "requires": "desktop-session"},
    {"id": "battery", "name": "BatteryBench", "measures": "Power consumption on physical laptops", "requires": "laptop"},
    {"id": "suspend", "name": "SuspendBench", "measures": "Sleep and resume reliability", "requires": "physical"},
    {"id": "store", "name": "StoreBench", "measures": "Catalogue and installation behaviour", "requires": "desktop-session"},
    {"id": "stability", "name": "StabilityBench", "measures": "Extended system operation (endurance)", "requires": "endurance"},
    {"id": "recovery", "name": "RecoveryBench", "measures": "Failure recovery performance", "requires": "desktop-session"},
]

CONFIGURATIONS = {
    "1.0-default": {
        "id": "1.0-default", "label": "1.0 Default",
        "description": "Original 1.0 baseline with full visual effects",
        "profile": "custom",
        "settings": {"performancePreset": "custom", "transparency": True, "perfShadows": True,
                     "dockMagnify": True, "motionLevel": "full"},
    },
    "1.0-reduced": {
        "id": "1.0-reduced", "label": "1.0 Reduced effects",
        "description": "Original 1.0 lightweight behaviour",
        "profile": "custom",
        "settings": {"performancePreset": "custom", "transparency": False, "perfShadows": False,
                     "dockMagnify": False, "motionLevel": "subtle"},
    },
    "1.1-balanced": {
        "id": "1.1-balanced", "label": "1.1 Balanced",
        "description": "General performance optimisation",
        "profile": "balanced",
        "settings": {"performancePreset": "balanced", "transparency": True, "perfShadows": True,
                     "dockMagnify": True, "motionLevel": "full"},
    },
    "1.1-low-power": {
        "id": "1.1-low-power", "label": "1.1 Low-power",
        "description": "New lightweight profile (power saver)",
        "profile": "low-power",
        "settings": {"performancePreset": "low-power", "transparency": False, "perfShadows": False,
                     "dockMagnify": False, "motionLevel": "full"},
    },
    "debian-clean-reference": {
        "id": "debian-clean-reference", "label": "Clean Debian reference",
        "description": "Comparable clean Debian desktop on identical hardware/workload (measured externally)",
        "profile": "external",
        "settings": {},
    },
}

WALLPAPER_RESOLUTIONS = ((1366, 768), (1920, 1080), (2560, 1440), (3840, 2160), (7680, 4320))


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[luminabench] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


# ----------------------------------------------------------------- statistics
def summarize(samples):
    """Return descriptive statistics or None for no samples."""
    vals = sorted(float(x) for x in (samples or []) if isinstance(x, (int, float)))
    n = len(vals)
    if n == 0:
        return None
    median = statistics.median(vals)
    mean = statistics.fmean(vals)
    p95 = vals[min(n - 1, max(0, int(round(0.95 * (n - 1)))))]
    if n >= 4:
        q = statistics.quantiles(vals, n=4, method="inclusive")
        iqr = q[2] - q[0]
    else:
        iqr = vals[-1] - vals[0]
    stdev = statistics.stdev(vals) if n >= 2 else 0.0
    return {
        "n": n, "median": round(median, 3), "mean": round(mean, 3),
        "min": round(vals[0], 3), "max": round(vals[-1], 3),
        "p95": round(p95, 3), "iqr": round(iqr, 3), "stdev": round(stdev, 3),
    }


def compare(a_samples, b_samples, lower_is_better=True):
    """Compare two configurations. Differences within variability are inconclusive."""
    a, b = summarize(a_samples), summarize(b_samples)
    if not a or not b:
        return {"verdict": "pending", "reason": "Not enough samples for both configurations",
                "a": a, "b": b}
    diff = b["median"] - a["median"]
    noise = max(a["iqr"], b["iqr"], a["stdev"], b["stdev"])
    out = {"a": a, "b": b, "difference": round(diff, 3), "noise": round(noise, 3)}
    if abs(diff) <= noise:
        out.update({"verdict": "inconclusive",
                    "reason": "Difference (%.3f) is not larger than run-to-run variability (%.3f)" % (abs(diff), noise)})
        return out
    better = (diff < 0) if lower_is_better else (diff > 0)
    out.update({"verdict": "b_better" if better else "a_better",
                "reason": "Difference (%.3f) exceeds variability (%.3f)" % (abs(diff), noise)})
    return out


# ----------------------------------------------------------------- /proc parsers
def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def parse_proc_stat(text):
    """Parse /proc/stat into {'cpu': {...}, 'cpus': [...]}."""
    out = {"cpu": None, "cpus": []}
    for line in (text or "").splitlines():
        parts = line.split()
        if not parts or not parts[0].startswith("cpu"):
            continue
        key = parts[0]
        try:
            vals = [float(x) for x in parts[1:]]
        except ValueError:
            continue
        names = ["user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal", "guest", "guest_nice"]
        row = {names[i]: (vals[i] if i < len(vals) else 0.0) for i in range(len(names))}
        if key == "cpu":
            out["cpu"] = row
        else:
            try:
                idx = int(key[3:])
            except ValueError:
                continue
            out["cpus"].append({"index": idx, **row})
    return out


def cpu_busy_percent(previous, current):
    """Busy CPU percentage from two /proc/stat cpu rows, or None when unknown.

    Excludes guest fields (already counted in user/nice), treats iowait as
    idle, clamps non-monotonic counters and returns None for resets or zero
    time deltas instead of pretending 0%.
    """
    if not previous or not current:
        return None
    fields = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")
    deltas = {}
    for k in fields:
        d = current.get(k, 0.0) - previous.get(k, 0.0)
        deltas[k] = max(0.0, d)
    total = sum(deltas.values())
    if total <= 0:
        return None
    idle = deltas["idle"] + deltas["iowait"]
    return round(max(0.0, min(100.0, 100.0 * (total - idle) / total)), 1)


def parse_proc_meminfo(text):
    out = {}
    for line in (text or "").splitlines():
        parts = line.split(":")
        if len(parts) != 2:
            continue
        key = parts[0].strip()
        toks = parts[1].split()
        if not toks:
            continue
        try:
            val = float(toks[0])
        except ValueError:
            continue
        if len(toks) > 1 and toks[1].lower() == "kb":
            val *= 1024
        out[key] = int(val)
    return out


def parse_proc_diskstats(text):
    read_sectors = 0
    write_sectors = 0
    for line in (text or "").splitlines():
        p = line.split()
        if len(p) < 10:
            continue
        try:
            read_sectors += int(p[5])
            write_sectors += int(p[9])
        except ValueError:
            continue
    return {"readBytes": read_sectors * 512, "writeBytes": write_sectors * 512}


def parse_proc_net_dev(text):
    rx = tx = 0
    for line in (text or "").splitlines():
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        if name.strip() == "lo":
            continue
        p = rest.split()
        if len(p) < 9:
            continue
        try:
            rx += int(p[0])
            tx += int(p[8])
        except ValueError:
            continue
    return {"rxBytes": rx, "txBytes": tx}


def parse_smaps_rollup(text):
    out = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(":"):
            key = parts[0][:-1]
            try:
                out[key] = int(parts[1]) * 1024  # kB -> bytes
            except ValueError:
                pass
    return out


def wallpaper_buffers_mib(bpp=4):
    return [{"resolution": "%dx%d" % (w, h),
             "mib": round(w * h * bpp / (1024.0 * 1024.0), 1)} for w, h in WALLPAPER_RESOLUTIONS]


# ----------------------------------------------------------------- measurements
def read_machine_info(proc_root="/proc"):
    cpu_model = None
    cores = None
    text = _read(os.path.join(proc_root, "cpuinfo"))
    if text:
        for line in text.splitlines():
            if ":" not in line:
                continue
            low = line.lower()
            value = line.split(":", 1)[1].strip()
            if low.startswith("model name") and cpu_model is None:
                cpu_model = value
            elif low.startswith("processor") and value.isdigit():
                cores = (cores or 0) + 1
    mem = parse_proc_meminfo(_read(os.path.join(proc_root, "meminfo")) or "")
    return {
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "cpuModel": cpu_model,
        "cores": cores,
        "memoryBytes": mem.get("MemTotal"),
        "powerProfile": None,
    }


def sample_idle(proc_root="/proc", duration=1.2, interval=0.5, sleep=time.sleep, clock=time.monotonic):
    """Sample CPU, memory, disk and network deltas from /proc (independent of the API)."""
    samples = []
    prev_cpu = None
    prev_disk = None
    prev_net = None
    prev_t = None
    start = clock()
    while True:
        now = clock()
        stat = parse_proc_stat(_read(os.path.join(proc_root, "stat")) or "")
        mem = parse_proc_meminfo(_read(os.path.join(proc_root, "meminfo")) or "")
        disk = parse_proc_diskstats(_read(os.path.join(proc_root, "diskstats")) or "")
        net = parse_proc_net_dev(_read(os.path.join(proc_root, "net", "dev")) or "")
        cur_cpu = stat.get("cpu")
        s = {"t": round(now - start, 3), "cpu": cpu_busy_percent(prev_cpu, cur_cpu),
             "memPercent": None, "diskReadBps": None, "diskWriteBps": None,
             "netRxBps": None, "netTxBps": None}
        total = mem.get("MemTotal")
        avail = mem.get("MemAvailable")
        if total and avail is not None:
            s["memPercent"] = round(100.0 * (total - avail) / total, 1)
        if prev_t is not None and now > prev_t:
            dt = now - prev_t
            s["diskReadBps"] = round(max(0, disk["readBytes"] - prev_disk["readBytes"]) / dt)
            s["diskWriteBps"] = round(max(0, disk["writeBytes"] - prev_disk["writeBytes"]) / dt)
            s["netRxBps"] = round(max(0, net["rxBytes"] - prev_net["rxBytes"]) / dt)
            s["netTxBps"] = round(max(0, net["txBytes"] - prev_net["txBytes"]) / dt)
        samples.append(s)
        prev_cpu, prev_disk, prev_net, prev_t = cur_cpu, disk, net, now
        if now - start >= duration:
            break
        sleep(interval)
    return samples


def pss_for_processes(names, proc_root="/proc"):
    """Find processes whose comm matches names and return PSS (bytes) from smaps_rollup."""
    if isinstance(names, str):
        names = (names,)
    names = tuple(str(n) for n in (names or ()) if n)
    found = []
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return found
    for entry in entries:
        if not entry.isdigit():
            continue
        comm = (_read(os.path.join(proc_root, entry, "comm")) or "").strip()
        if not comm:
            continue
        if not any(n in comm for n in names):
            continue
        roll = parse_smaps_rollup(_read(os.path.join(proc_root, entry, "smaps_rollup")) or "")
        found.append({"pid": int(entry), "name": comm,
                      "pssBytes": roll.get("Pss"), "rssBytes": roll.get("Rss")})
    return found


def file_bench(workdir=None, counts=(50, 250)):
    """Create/list/stat/delete small files in a temp dir; returns ms timings."""
    root = tempfile.mkdtemp(prefix="luminabench-", dir=workdir)
    result = {"counts": {}, "note": "Temporary directory created and removed by the benchmark."}
    try:
        for n in counts:
            d = os.path.join(root, "d%d" % n)
            os.makedirs(d, exist_ok=True)
            t0 = time.perf_counter()
            for i in range(n):
                with open(os.path.join(d, "file-%04d.txt" % i), "w", encoding="utf-8") as f:
                    f.write("x" * 64)
            create_ms = (time.perf_counter() - t0) * 1000
            t0 = time.perf_counter()
            listed = os.listdir(d)
            list_ms = (time.perf_counter() - t0) * 1000
            t0 = time.perf_counter()
            for name in listed:
                os.stat(os.path.join(d, name))
            stat_ms = (time.perf_counter() - t0) * 1000
            t0 = time.perf_counter()
            for name in listed:
                os.unlink(os.path.join(d, name))
            delete_ms = (time.perf_counter() - t0) * 1000
            result["counts"][str(n)] = {
                "createMs": round(create_ms, 1), "listMs": round(list_ms, 2),
                "statMs": round(stat_ms, 1), "deleteMs": round(delete_ms, 1),
            }
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return result


def _pending(reason):
    return {"status": "pending", "reason": reason, "metrics": {}, "samples": [], "stats": {}}


def run(profile="1.1-balanced", quick=True, proc_root="/proc", workdir=None, duration=None,
        sleep=time.sleep, clock=time.monotonic, api_url=None):
    """Run the benchmarks that can be measured in this environment."""
    if profile not in CONFIGURATIONS:
        raise ValueError("Unknown profile: %s (expected one of %s)" % (profile, ", ".join(CONFIGURATIONS)))
    cfg = CONFIGURATIONS[profile]
    dur = duration if duration is not None else (1.2 if quick else 5.0)
    counts = (40, 200) if quick else (100, 1000, 5000)

    report = {
        "format": "luminabench",
        "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "profile": profile,
        "configuration": cfg,
        "quick": bool(quick),
        "machine": read_machine_info(proc_root),
        "benchmarks": {},
        "note": ("Only measured values are reported. Benchmarks requiring a reboot, physical laptop, "
                 "desktop session or endurance run are marked pending and are never estimated."),
    }

    # IdleBench — direct /proc measurement
    samples = sample_idle(proc_root=proc_root, duration=dur, interval=min(0.5, max(0.05, dur / 3.0)),
                          sleep=sleep, clock=clock)
    cpu_vals = [s["cpu"] for s in samples if isinstance(s.get("cpu"), (int, float))]
    mem_vals = [s["memPercent"] for s in samples if isinstance(s.get("memPercent"), (int, float))]
    if cpu_vals:
        report["benchmarks"]["idle"] = {
            "status": "measured",
            "samples": samples,
            "metrics": {
                "cpuMedianPercent": summarize(cpu_vals)["median"],
                "cpuP95Percent": summarize(cpu_vals)["p95"],
                "memPercentMedian": summarize(mem_vals)["median"] if mem_vals else None,
                "diskWriteBpsMedian": summarize([s["diskWriteBps"] for s in samples if s.get("diskWriteBps") is not None])["median"]
                if any(s.get("diskWriteBps") is not None for s in samples) else None,
                "netTxBpsMedian": summarize([s["netTxBps"] for s in samples if s.get("netTxBps") is not None])["median"]
                if any(s.get("netTxBps") is not None for s in samples) else None,
            },
            "stats": {"cpu": summarize(cpu_vals), "memPercent": summarize(mem_vals) if mem_vals else None},
            "note": "Measured from %s/stat, meminfo, diskstats and net/dev." % proc_root,
        }
    else:
        report["benchmarks"]["idle"] = _pending("No /proc/stat samples were readable in this environment")

    # MemoryBench — meminfo + PSS + wallpaper buffer arithmetic
    mem = parse_proc_meminfo(_read(os.path.join(proc_root, "meminfo")) or "")
    total = mem.get("MemTotal")
    avail = mem.get("MemAvailable")
    procs = pss_for_processes(("lumina-shell", "WebKitWebProcess", "WebKitNetworkProcess"), proc_root)
    pss_total = sum(p["pssBytes"] for p in procs if p.get("pssBytes"))
    report["benchmarks"]["memory"] = {
        "status": "measured" if total else "pending",
        "reason": None if total else "Meminfo was not readable",
        "metrics": {
            "totalBytes": total, "availableBytes": avail,
            "usedPercent": round(100.0 * (total - avail) / total, 1) if total and avail is not None else None,
            "luminaPssBytes": pss_total if procs else None,
            "luminaProcessCount": len(procs) if procs else 0,
            "wallpaperBuffersMiB": wallpaper_buffers_mib(),
        },
        "samples": procs,
        "stats": {},
        "note": ("PSS measured from /proc/<pid>/smaps_rollup for running Lumina processes."
                 if procs else "No running Lumina processes found; PSS pending. Wallpaper buffer figures are arithmetic estimates for one uncompressed 32-bit buffer each."),
    }

    # FileBench — always measurable
    fb = file_bench(workdir=workdir, counts=counts)
    report["benchmarks"]["file"] = {
        "status": "measured",
        "metrics": fb["counts"],
        "samples": [],
        "stats": {},
        "note": fb["note"],
    }

    # LaunchBench / SearchBench — API latency probe only when explicitly requested
    if api_url:
        import urllib.parse
        import urllib.request
        parsed = urllib.parse.urlsplit(str(api_url))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            report["benchmarks"]["launch"] = _pending("API probe requires an http(s) URL")
        else:
            # Never echo query strings (they may carry an API token) into reports or logs.
            safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))

            def probe(url):
                vals = []
                for _ in range(5):
                    t0 = time.perf_counter()
                    try:
                        with urllib.request.urlopen(url, timeout=3) as r:
                            r.read(65536)
                        vals.append((time.perf_counter() - t0) * 1000.0)
                    except Exception as e:
                        _log("API latency probe failed for %s" % safe_url, e)
                return vals
            st = probe(safe_url.rstrip("/") + "/api/stats")
            report["benchmarks"]["launch"] = ({
                "status": "measured", "metrics": {"apiStatsLatencyMsMedian": summarize(st)["median"]},
                "samples": st, "stats": summarize(st),
                "note": "Only API latency was probed; full LaunchBench requires a desktop session (lumina-app launch timing).",
            } if st else _pending("API probe failed at %s" % safe_url))
    else:
        report["benchmarks"]["launch"] = _pending("Requires a running LuminaOS desktop session (pass --api http://127.0.0.1:<port>)")
        report["benchmarks"]["search"] = _pending("Requires a running LuminaOS desktop session")

    for fam in FAMILIES:
        if fam["id"] in report["benchmarks"]:
            continue
        reason = {
            "reboot": "Requires a boot timing harness across a real reboot",
            "laptop": "Requires a physical laptop battery measurement",
            "physical": "Requires physical hardware suspend/resume",
            "endurance": "Requires an endurance run (see tools/endurance.py)",
            "desktop-session": "Requires a running LuminaOS desktop session",
        }.get(fam["requires"], "Not measured in this environment")
        report["benchmarks"][fam["id"]] = _pending(reason)
    return report


def render_markdown(report):
    lines = []
    lines.append("# LuminaBench report")
    lines.append("")
    m = report.get("machine") or {}
    cfg = report.get("configuration") or {}
    lines.append("- **Generated:** %s" % report.get("generated"))
    lines.append("- **Profile:** %s — %s" % (report.get("profile"), cfg.get("label", "")))
    lines.append("- **Machine:** %s; %s; %s cores; kernel %s" % (
        m.get("hostname"), m.get("cpuModel") or "unknown CPU", m.get("cores") or "unknown", m.get("kernel")))
    lines.append("- **Mode:** %s" % ("quick" if report.get("quick") else "full"))
    lines.append("")
    lines.append("| Benchmark | Measures | Status | Value / notes |")
    lines.append("|---|---|---|---|")
    for fam in FAMILIES:
        b = (report.get("benchmarks") or {}).get(fam["id"]) or {}
        status = b.get("status", "pending")
        if status == "measured":
            metrics = b.get("metrics") or {}
            val = ", ".join("%s=%s" % (k, v) for k, v in list(metrics.items())[:3])
            if fam["id"] == "idle" and metrics.get("cpuMedianPercent") is not None:
                val = "CPU median %s%%, p95 %s%%, idle disk write %s B/s" % (
                    metrics.get("cpuMedianPercent"), metrics.get("cpuP95Percent"), metrics.get("diskWriteBpsMedian"))
            elif fam["id"] == "file":
                val = "; ".join("%s files: create %s ms, list %s ms" % (k, v["createMs"], v["listMs"])
                                for k, v in metrics.items())
        else:
            val = "Pending — %s" % (b.get("reason") or "not measured")
        lines.append("| %s | %s | %s | %s |" % (fam["name"], fam["measures"], status, val))
    lines.append("")
    lines.append("_Pending values are intentional: a target is a hypothesis until measured on a defined machine._")
    lines.append("")
    return "\n".join(lines)


def render_template():
    """The reporting template from Master Plan section 14.1 with deliberate Pending cells."""
    rows = [
        "Idle CPU median", "CPU 95th percentile", "Idle RAM", "Desktop PSS",
        "Shell process count", "Memory after 8 hours", "Boot time", "Cold Files launch",
        "Warm Files launch", "Start menu response", "Long-frame frequency",
        "Idle disk writes", "Background network traffic",
    ]
    cols = ["1.0 Default", "1.0 Reduced", "1.1 Balanced", "1.1 Low-power"]
    out = ["| Metric | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for r in rows:
        out.append("| " + r + " | " + " | ".join(["Pending"] * len(cols)) + " |")
    return "\n".join(out)
