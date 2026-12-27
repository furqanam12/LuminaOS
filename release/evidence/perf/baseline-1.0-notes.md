# C-01 — LuminaOS 1.0 baseline (independent measurement)

Recorded against the final LuminaOS 1.1 ISO sha256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`
(gate rule: every gate-evidence entry must reference the final ISO). The 1.0 numbers
below were measured on the real LuminaOS 1.0 release ISO, not on 1.1.

## Measurement setup

- ISO: `E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso`, sha256 `16a8802f…` (the published 1.0 release image).
- VM: VirtualBox 7.2.22 `LuminaOS-1.0-Baseline`, live session, 2048 MB RAM, 2 vCPU, VBoxSVGA 128 MB, 1024x768, NAT.
- Guest: live user `lumina` (auto-login), kernel 6.12.117+deb13-amd64, 2 cores (Intel Core i7-7500U, host 4 cores / 7.3 GB RAM).
- Tools: `tools/luminabench.py` (profiles `1.0-default` and `1.0-reduced`, `--full`), plus a 60 s `/proc/stat` idle probe (`idle_mem_probe.py`).
- The auto-started Welcome app (WebKitWebProcess at 87% CPU) was closed before the idle probe; the 1.0-default run itself was taken with the desktop as it settles after login.
- Raw files: `luminabench-1.0-default.json/.md`, `luminabench-1.0-reduced.json/.md`, `idle_mem_1.0.json`, `environment.txt`, `ps-top-before.txt`, `ps-top-after.txt`.

## 1.0 results

| Metric | 1.0-default | 1.0-reduced |
|---|---|---|
| IdleBench CPU median / p95 | 1.0% / 18.2% | 1.0% / 15.8% |
| Idle disk write | 0.0 B/s | 0.0 B/s |
| MemoryBench used | 57.5% of 2 GB (available 879,968,256 B) | 56.6% (available 898,031,616 B) |
| FileBench 100 files create / list | 3.3 ms / 0.06 ms | 2.9 ms / 0.07 ms |
| FileBench 1000 files create / list | 30.7 ms / 0.52 ms | 33.8 ms / 0.62 ms |
| FileBench 5000 files create / list | 154.9 ms / 3.17 ms | 184.2 ms / 2.25 ms |

60 s idle probe (`idle_mem_1.0.json`, 1 s samples, 114 processes):

- `/proc/stat` CPU: median 0.5%, mean 3.38%, p95 30.1%, max 39.5% — periodic bursts of 30–39% roughly every 15 s (Xorg ~26% CPU, WebKit processes).
- API-reported CPU (31 samples): median 0.7%, mean 3.76%, p95 18.5%, max 30.7%; API latency median 4.06 ms, p95 5.96 ms.
- Memory: 1121 MiB used of 1973 MiB (57.2%), no swap. lumina-shell PSS 131.8 MB (RSS 262.6 MB); lumina-session + lightdm + Xorg PSS 159.5 MB total. Top RSS: five WebKitWebProcess instances 232–351 MB each (shell widgets/apps).
- Note: in the 1.0 probe the WebKit processes were listed by truncated `comm` (`WebKitWebProces`); the probe was fixed afterwards to read full `cmdline` so 1.1 PSS totals include them.

## 1.0 vs 1.1 comparison

See `comparison-1.0-vs-1.1.md` (written after the 1.1 runs on the installed system).
