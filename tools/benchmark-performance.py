#!/usr/bin/env python3
"""Read-only idle benchmark. Run inside LuminaOS with the desktop signed in.

Example: python3 tools/benchmark-performance.py --label baseline --seconds 30
Run again with --label low-power after selecting Settings > System > Performance.
This samples the API; it does not launch apps, change settings or measure FPS.
"""
import argparse
import datetime
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_json(base, endpoint, headers=None):
    start = time.perf_counter()
    req = urllib.request.Request(base + endpoint, headers=headers or {})
    with _OPENER.open(req, timeout=8) as response:
        result = json.load(response)
    return result, (time.perf_counter() - start) * 1000


def api_token():
    """Per-boot API token; data endpoints require it since the 1.1 hardening."""
    try:
        path = os.path.join(os.path.expanduser("~"), ".cache", "lumina", "api-token")
        with open(path) as f:
            tok = f.read().strip()
        return tok or None
    except OSError:
        return None


def summary(values):
    return {"mean": round(statistics.mean(values), 2),
            "median": round(statistics.median(values), 2),
            "min": round(min(values), 2), "max": round(max(values), 2)}


def validate_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or parsed.username or parsed.password):
        return "--url must be a loopback HTTP origin without credentials or a path"
    return None


def _self_test():
    import http.server
    import tempfile
    import threading
    checks = 0

    def check(cond, msg):
        nonlocal checks
        if not cond:
            raise AssertionError(msg)
        checks += 1

    check(summary([1, 2, 3, 4]) == {"mean": 2.5, "median": 2.5, "min": 1, "max": 4}, "summary stats")
    check(summary([5]) == {"mean": 5, "median": 5, "min": 5, "max": 5}, "summary single")
    for good in ("http://127.0.0.1:7700", "http://localhost:7700/", "http://[::1]:7700"):
        check(validate_url(good) is None, "valid url " + good)
    for bad in ("https://127.0.0.1:7700", "http://example.com:7700", "http://127.0.0.1:7700/path",
                "http://127.0.0.1:7700/?x=1", "http://user:pass@127.0.0.1:7700", "http://127.0.0.1:7700/#frag"):
        check(validate_url(bad) is not None, "invalid url " + bad)
    old_home = os.environ.get("HOME")
    old_profile = os.environ.get("USERPROFILE")
    with tempfile.TemporaryDirectory(prefix="lumina-bench-") as tmp:
        os.environ["HOME"] = tmp
        os.environ["USERPROFILE"] = tmp
        try:
            check(api_token() is None, "missing token")
            os.makedirs(os.path.join(tmp, ".cache", "lumina"))
            with open(os.path.join(tmp, ".cache", "lumina", "api-token"), "w") as f:
                f.write("tok-123\n")
            check(api_token() == "tok-123", "token read")
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home
            if old_profile is None:
                os.environ.pop("USERPROFILE", None)
            else:
                os.environ["USERPROFILE"] = old_profile

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/ping":
                body = b'{"ok": true, "value": 7}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:%d" % server.server_address[1]
        data, latency = read_json(base, "/api/ping")
        check(data == {"ok": True, "value": 7}, "read_json payload")
        check(latency >= 0, "read_json latency")
        try:
            read_json(base, "/api/missing")
            check(False, "read_json 404 must raise")
        except urllib.error.HTTPError as exc:
            check(exc.code == 404, "read_json 404 status")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)
    print("Benchmark self-test: %d checks passed" % checks)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30, help="Idle sample count (5 to 600)")
    parser.add_argument("--label", default="baseline", help="Identify this benchmark run")
    parser.add_argument("--url", default="http://127.0.0.1:7700", help="Local Lumina API origin")
    parser.add_argument("--self-test", action="store_true", help="Run built-in checks and exit")
    args = parser.parse_args()
    if args.self_test:
        return _self_test()
    err = validate_url(args.url)
    if err:
        parser.error(err)
    if not 5 <= args.seconds <= 600:
        parser.error("--seconds must be between 5 and 600")
    base = args.url.rstrip("/")
    auth = {"X-Lumina-Token": api_token()} if api_token() else {}
    cpu, memory, latency = [], [], []
    try:
        settings, _ = read_json(base, "/api/settings", auth)
        read_json(base, "/api/stats", auth)  # Establish a CPU-time baseline; do not count it.
        started = time.monotonic()
        for index in range(args.seconds):
            due = started + (index + 1) * 1.05
            time.sleep(max(0.0, due - time.monotonic()))
            sample, elapsed = read_json(base, "/api/stats", auth)
            values = (float(sample["cpu"]), float(sample["mem"]["used"]) / (1024 * 1024), elapsed)
            if not all(math.isfinite(value) for value in values):
                raise ValueError("The API returned a non-finite measurement")
            cpu.append(values[0]); memory.append(values[1]); latency.append(values[2])
        duration = time.monotonic() - started
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError) as error:
        print("Benchmark failed: " + str(error) + ". Run inside the signed-in LuminaOS desktop.", file=sys.stderr)
        return 1
    result = {
        "label": args.label,
        "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": "Idle system CPU/RAM and statistics API latency; not boot time, app startup or FPS",
        "samples": len(cpu), "elapsed_seconds": round(duration, 2), "sample_interval_seconds": 1.05,
        "performance_settings": {key: settings.get(key) for key in
                                 ("performancePreset", "reduceMotion", "transparency", "dockMagnify", "perfShadows", "widgets")},
        "system_cpu_percent": summary(cpu), "system_ram_used_mib": summary(memory),
        "stats_api_latency_ms": summary(latency),
    }
    command = shutil.which("systemd-analyze") if sys.platform.startswith("linux") else None
    if command:
        try:
            output = subprocess.run([command, "time"], capture_output=True, text=True, timeout=5)
            if output.returncode == 0:
                result["systemd_boot_timing"] = output.stdout.strip()
                result["boot_timing_note"] = "systemd service-start timing; not time until the desktop is usable"
        except (OSError, subprocess.SubprocessError):
            pass
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
