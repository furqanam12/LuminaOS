# Performance evidence (C-01..C-03, C-05..C-08)

All 1.1 files in this directory are real outputs from one run on the installed
LuminaOS 1.1 system (final ISO sha256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
manifest gitRevision `226bf53`), VM `LuminaOS-1.1-InstallTest`: VirtualBox 7.2.22,
2048 MB RAM, 2 vCPU, VBoxSVGA 128 MB, 1024x768, NAT, installed to a 20 GB ext4 VDI,
logged in as `furqan`. The 2 h endurance sampler was running alongside (one `/proc`
+ API sample every 30 s). The run started 2026-12-25T17:16:10Z and finished 17:21:01Z
(`run_perf.log`); the launch and frame probes were re-run at 17:55–17:57Z and
18:12–18:14Z after the probe scripts were fixed (see "Probe fixes" below).

## Files

| File | What it is |
|---|---|
| `baseline-1.0-notes.md` | C-01: the independent 1.0 baseline measured on the published 1.0 ISO (`16a8802f…`) in a live VM |
| `comparison-1.0-vs-1.1.md` | 1.0 vs 1.1 side-by-side with machine differences and caveats |
| `luminabench-1.0-default.{json,md}`, `luminabench-1.0-reduced.{json,md}`, `idle_mem_1.0.json`, `environment.txt`, `ps-top-*.txt` | raw 1.0 baseline outputs |
| `luminabench-balanced.{json,md}` | C-02: `tools/luminabench.py --profile 1.1-balanced --full --duration 30` on the installed system |
| `luminabench-lowpower.{json,md}` | C-03: same with `performancePreset=low-power` applied through `POST /api/settings` |
| `idle_mem_balanced.json`, `idle_mem_lowpower.json` | C-05/C-06: 60 s / 30 s `/proc/stat` idle CPU + per-process CPU + memory/PSS (all lumina/WebKit processes via full cmdline) + API stats |
| `benchmark-performance-balanced.json`, `benchmark-performance-lowpower.json` | `tools/benchmark-performance.py --seconds 60` (API latency, system CPU/RAM, systemd boot timing) |
| `launch.json`, `launch.log` | C-07: 8 built-in apps launched through `POST /api/app/open`, request → mapped X window (API window list + `XGetWindowAttributes` IsViewable) and request → process visible in `/proc`; round 1 = first launch by the probe in this session, round 2 = relaunch after close |
| `frame-balanced.json`, `frame-lowpower.json`, `frame-*.log` | C-08 raw: XDamage frame probe over 6 real UI animations (Start, Control Centre, notifications, Launchpad, dock hover sweep, File Explorer open/close) |
| `frame-summary.{json,md}` | C-08 digest: per-scenario shell timeline + main animation burst stats |
| `validate-guest.json` | `tools/validate-guest.py` on the installed system: 36/38 (the 2 misses are the installer launcher/shortcut intentionally removed by `lumina-live-cleanup`) |
| `environment-1.1-installed.txt` | kernel, CPU, memory/swap, xrandr, glxinfo (llvmpipe), top RSS, lumina processes, systemd-analyze, df |
| `settings-before.json`, `settings-lowpower-check.json`, `settings-after.json` | settings state before, during and after the low-power run |
| `run_perf.log` | guest-side log of the whole suite |

## Headline numbers (installed 1.1, 2 GB / 2 vCPU, 1024x768, software rendering)

- Idle CPU (60 s `/proc/stat`): median 1.01%, mean 1.77%, p95 8.12%, max 9.69% (balanced);
  median 0.98%, mean 1.24%, p95 4.12% (low-power). LuminaBench IdleBench: median 0.0% / p95 7.1%
  (balanced), median 1.0% / p95 5.2% (low-power); idle disk write 0.0 B/s.
- Memory: 72.8% used (1436 MiB of 1974 MiB, 537 MiB available) balanced; 74.0% (1460 MiB)
  low-power; 1973 MiB swap file, 315 MiB swapped at the environment snapshot; lumina PSS
  total 1136.7 MiB across 23 processes (shell + WebKit).
- App launch (request → mapped window): cold 0.99–4.62 s, warm 0.01–4.22 s; process visible
  in 20–152 ms; API response 2.9–68.1 ms.
- Frames: shell combined timeline 17.6–35.5 fps balanced / 7.8–28.7 fps low-power across the
  six scenarios; the animating overlay's main burst 21.6–30.1 fps balanced (median interval
  21–46 ms) and 17.7–28.9 fps low-power; dock hover burst 21.0 fps balanced / 89.8 fps low-power.

## Probe fixes (honesty note)

The first perf pass at 17:16–17:21Z ran `launch_probe.py` and `frame_probe.py` against a
`probe_lib.py` that freed an X class-hint string through a Python bytes buffer
(`munmap_chunk(): invalid pointer`), so both probes aborted and the suite continued without
them (`run_perf.log` records the two failures). `probe_lib.py` was fixed to keep the raw
`XClassHint` pointers, the window label lookup now resolves xfwm4 frame windows through
their named client child, and the probes were re-run at 17:55–17:57Z (launch) and
18:12–18:14Z (frames). The files here are from the fixed runs. The launch probe's "cold"
round is the first launch by the probe in this session; the VM had already run the UX
verification checks and an earlier probe attempt, so the page cache was partly warm.
