# Memory analysis — idle RAM 57.2% → 72.8% and the quiet-period +37 MiB/h

**Verdict: not a leak.** The 57.2% → 72.8% jump is mostly a measurement and
configuration difference — a post-UX-run snapshot with swap active compared
against a fresh live session with no swap, plus a 1.0 PSS total that excluded
WebKit — on top of a real ~0.47 GiB increase in the 1.1 shell's **total**
footprint (RAM + swap), held by the five WebKitWebProcess shell views (larger
UI pages, the full en+ur i18n bundle loaded into every view, desktop widgets,
and a post-activity heap high-water mark). The 1.1 system does lean on swap,
but its page cache is **smaller** than 1.0's, not bigger.

The quiet-period +37 MiB/h is an artifact of the window definition: the
18:00–19:14Z "quiet" window includes the 18:12–18:14Z frame probe (+62 MiB
step, +43 MiB residual after the probe process exits) and ends at a local peak
(983.2 MiB). The truly quiet pre-probe window (18:00–18:12Z) is flat at
909 ± 2.8 MiB (Theil–Sen −3.2 MiB/h, Mann–Kendall τ −0.036). The post-frame
late window (18:25–19:09Z) does drift +26–29 MiB/h, but it plateaus in the
last 10 minutes (last 15 min: −4.5 MiB/h, τ −0.215), and the total footprint
(RAM + swap) **fell** from 1752.6 MiB at 17:16Z to 1604.1 MiB at 19:42Z and
1610 MiB at 20:24Z. Process count (140–144), open FDs (4480–4640), `/tmp`
(28.7 MB flat) and log volume (+60 KB/h, capped audit log) show no leak.

No code change was made: the code audit found no unbounded idle cache, dict or
list in `src/lib/lumina` or `src/ui` JS (all long-lived containers are
bounded; see §5). Recommendations for measurement and footprint reduction are
in §7.

---

## 1. Evidence and method

Read from the canonical tree at `master` (commit `3caa2ff`; the reliability
and perf evidence was committed on `master` in `86f38c4` and is **not** present
on branch `1.1.1`, so this file is added on `fix/memory` without the raw
evidence files):

- `release/evidence/reliability/endurance-2h.json` (241 samples, 30 s interval,
  2026-12-25 17:14:07Z → 19:14:07Z), `endurance-summary.{json,md}`,
  `endurance.log`, `README.md`
- `release/evidence/reliability/lowmem.json` + `.log` (19:42Z)
- `release/evidence/reliability/sleep-resume.json` + `sleep_{before,after}.json`
  (20:24–20:26Z)
- `release/evidence/reliability/net-disconnect.json` + `net_{baseline,offline,reconnect}.json`
  (20:22–20:23Z)
- `release/evidence/perf/idle_mem_1.0.json`, `idle_mem_balanced.json`,
  `idle_mem_lowpower.json`, `luminabench-1.0-*.json`, `luminabench-{balanced,lowpower}.json`,
  `environment.txt`, `environment-1.1-installed.txt`, `ps-top-{before,after}.txt`,
  `baseline-1.0-notes.md`, `comparison-1.0-vs-1.1.md`, `run_perf.log`,
  `frame-balanced.json`, `frame-lowpower.json`, `launch.json`
- `release/evidence/ux/795b7ae8/ux-evidence.{json,log}` (UX run 17:07–17:10Z)
- `tools/endurance.py`, `src/bin/lumina-shell`, `src/bin/lumina-app`,
  `src/lib/lumina/*.py`, `src/ui/**` (1.1.1 worktree, which differs from the
  ISO's `226bf53` only in post-ISO UI/a11y/i18n fixes; `lumina-shell` is
  identical between `226bf53` and `1.1.1`).

VM: VirtualBox 7.2.22, 2048 MB RAM / 2 vCPU, VBoxSVGA 128 MB, 1024×768,
llvmpipe, installed LuminaOS 1.1 (final ISO `795b7ae8`, gitRevision `226bf53`),
kernel 6.12.122, WebKitGTK 2.54.3 (per `docs/MOTION-SYSTEM.md` and
`CHANGELOG.md`). The 1.0 baseline was measured on the published 1.0 live ISO
(`16a8802f`, kernel 6.12.117) in a separate 2048 MB / 2 vCPU VM.

All slopes below are computed from `endurance-2h.json` samples with
`memory_bytes = MemTotal − MemAvailable` (MiB = bytes / 1048576). OLS =
ordinary least squares; TS = Theil–Sen; MK = Mann–Kendall τ (no tie
correction). "Total footprint" = RAM used + swap used.

---

## 2. What holds the memory (1.1 idle snapshot, 17:16:12Z)

`idle_mem_balanced.json` (60 s probe, uptime 935.4 s, 2 min into the endurance
run, 6 min after the UX run ended at 17:10:36Z):

| Component | MiB | Notes |
|---|---:|---|
| MemTotal | 1973.6 | 2 GB VM |
| **Used (total − available)** | **1436.5 (72.8%)** | MemAvailable 537.2 MiB |
| Free | 152.5 | |
| Buffers | 9.8 | |
| Cached | 594.4 | includes shmem |
| SReclaimable | 39.4 | |
| Shmem | 110.8 | tmpfs / shared memory |
| Swap total / used | 1974.0 / **316.1** | 1973 MiB swapfile, created on first boot of installed 1.1 |

Process holders (PSS from `/proc/<pid>/smaps_rollup`; swapPss is the swapped-out
part of PSS; RSS is resident and double-counts shared pages):

| Process (PID) | PSS MiB | RSS MiB | swapPss MiB | PSS + swapPss | Likely view (inferred) |
|---|---:|---:|---:|---:|---|
| WebKitWebProcess 8534 | 322.8 | 476.2 | 40.5 | 363.3 | overlay (largest page, 65.6 KB HTML) |
| WebKitWebProcess 8116 | 234.9 | 375.6 | 71.1 | 306.0 | desktop (spawned first at boot) |
| WebKitWebProcess 8532 | 194.3 | 332.4 | 43.6 | 237.9 | dock |
| WebKitWebProcess 10030 | 140.0 | 277.8 | 0.0 | 140.0 | toasts (spawned later, on first notification) |
| WebKitWebProcess 8530 | 99.6 | 236.5 | 25.5 | 125.1 | topbar |
| **5 WebKitWebProcess total** | **991.6** | **1698.5** | **180.7** | **1172.3** | |
| lumina-shell 7787 | 120.5 | 273.2 | 37.3 | 157.8 | Python/GTK/WebKit host |
| WebKitNetworkProcess 8111 | 12.1 | 51.9 | 7.8 | 19.9 | |
| xfwm4 7683 | 11.5 | 34.6 | 2.1 | 13.6 | |
| Xorg 1393 | (not measured) | 167.8 | — | — | llvmpipe software rendering |
| xfce4-terminal 12150 | — | 46.7 | — | — | endurance terminal |
| nm-applet 7841 | — | 37.1 | — | — | |
| python3 probe 12676 | — | 25.6 | — | — | the 60 s probe itself |

The probe's `luminaPssTotalMiB` is 1136.7 MiB across 23 matched processes
(5 WebKitWebProcess + WebKitNetworkProcess + lumina-shell + xfwm4 + Xorg +
lightdm + VBoxClient/VBoxService + ssh-agent + small helpers). The five
WebKitWebProcess views alone are **991.6 MiB PSS + 180.7 MiB swapPss =
1172.3 MiB**, i.e. ~82% of the 1436.5 MiB RAM used and ~73% of the 1604 MiB
settled total footprint. The overlay view is the single largest holder
(363.3 MiB PSS + swapPss), even though its window is hidden at idle.

Swap timeline (the kernel moves cold pages out as pressure rises):

| Time (UTC) | Event | RAM used | Swap used | Total footprint |
|---|---|---:|---:|---:|
| 17:16:12 | idle probe (post-UX run) | 1436.5 (72.8%) | 316.1 | 1752.6 |
| 17:21:01 | environment snapshot (`free -m`) | 1406 | 315 | 1721 |
| 18:00:08 | quiet window start (endurance) | 914.2 (46.3%) | not sampled | — |
| 19:42:17 | lowmem baseline (pre-hog) | 802.7 (40.7%) | 801.4 | 1604.1 |
| 19:42:47 | after lowmem pressure released | 609.7 (30.9%) | 1009.5 | 1619.2 |
| 20:22:08 | net baseline | 582.8 (29.5%) | 985.0 | 1567.8 |
| 20:24:24 | sleep before | 630 (`free -m`; API 632.6, 32.1%) | 980.9 | 1610.9 |
| 20:26:00 | sleep after | 642 (`free -m`; API 643.8, 32.6%) | 971.2 | 1613.2 |

The installed 1.1 system creates a RAM-sized swapfile on first boot
(`system/usr/libexec/lumina/lumina-swap-setup`, LUMI-26); the 1.0 live ISO had
no swap at all (`swapTotalBytes: 0`). With swap active, RAM-only "used%" is
not a measure of memory pressure: the kernel moved ~485 MiB more to swap
between 17:16 and 19:42, which is why RAM used fell to 40.7% and then 30.9%
while the total footprint stayed ~1.60–1.62 GiB. The low-memory test
(`lowmem.json`) confirmed the system survives a 1056 MiB hog (MemAvailable
196.7 MiB, swap 906.9 MiB): shell pid 7787 alive, API answered in 2.0–3.5 ms,
Calculator launched in 880.5 ms under pressure and 1518.2 ms after release,
no OOM lines.

---

## 3. 1.0 vs 1.1 — what actually changed

| Metric (idle probe) | 1.0 live ISO (`idle_mem_1.0.json`) | 1.1 installed (`idle_mem_balanced.json`) | Δ |
|---|---:|---:|---:|
| RAM used | 1128.1 MiB (57.2%) | 1436.5 MiB (72.8%) | **+308.4 MiB** |
| MemAvailable | 845.6 MiB | 537.2 MiB | −308.4 MiB |
| Free | 373.3 MiB | 152.5 MiB | −220.8 MiB |
| Buffers | 0.05 MiB | 9.8 MiB | +9.7 MiB |
| Cached | 642.7 MiB | 594.4 MiB | **−48.3 MiB** |
| SReclaimable | 18.7 MiB | 39.4 MiB | +20.7 MiB |
| Shmem | 51.4 MiB | 110.8 MiB | +59.4 MiB |
| Swap used | 0 | 316.1 MiB | **+316.1 MiB** |
| Total footprint (RAM + swap) | 1128.1 MiB | 1752.6 MiB (17:16) → **1604–1610 MiB settled** | **+476 MiB settled** |
| Processes | 114 | 146 (probe) / 140–144 (quiet) | +26–32 |
| WebKitWebProcess count | 5 | 5 | 0 |
| WebKitWebProcess RSS sum | 1420.7 MiB | 1698.5 MiB | +277.8 MiB (+19.6%) |
| WebKitWebProcess PSS sum | not measured (probe bug) | 991.6 MiB (+180.7 swapPss) | — |
| lumina-shell PSS / RSS | 131.8 / 262.6 MiB | 120.5 / 273.2 MiB (+37.3 swapPss) | +26.0 MiB footprint |
| Xorg RSS | 122.4 MiB | 167.8 MiB | +45.4 MiB |
| xfwm4 PSS / RSS | 27.4 / 91.5 MiB | 11.5 / 34.6 MiB (+2.1 swapPss) | −13.8 MiB footprint (PSS+swapPss) |
| WebKitNetworkProcess RSS | 84.3 MiB | 51.9 MiB (PSS 12.1 + 7.8 swapPss) | smaller |
| `luminaPssTotalMiB` | 159.5 MiB (excludes WebKit) | 1136.7 MiB (includes WebKit) | not comparable |

**"1.1 keeps a bigger cache" is not supported.** Cached is 48.3 MiB *smaller*
on 1.1 (594.4 vs 642.7 MiB) and `buff/cache` is 646 vs 661 MiB in the
`free -m` snapshots. The growth is anonymous/WebKit memory (+~300 MiB RAM used,
+~340–440 MiB WebKit footprint) and shmem (+59.4 MiB), plus swap use.

**"1.1 leans on swap" is true.** 316.1 MiB at 17:16, 801.4 MiB at 19:42,
1009.5 MiB after the lowmem pressure, 980.9 MiB at 20:24. The swapfile is a
1.1 installed-system feature (1973 MiB); 1.0 live had none. The kernel uses it
as a cold tier for the shell's WebKit pages, which is why the RAM-only idle
figure drops to 46.3% at 18:00 and 30–33% after 19:42 while the total footprint
stays ~1.60–1.61 GiB.

**The 1.0 PSS total is not comparable.** The 1.0 probe matched processes by
truncated 15-char `comm` and missed the WebKit processes entirely, so its
`luminaPssTotalMiB` 159.5 MiB covers only lumina-shell/xfwm4/lightdm/Xorg.
The 1.0 WebKitWebProcess RSS sum was 1420.7 MiB. Scaling 1.1's per-process
PSS/RSS ratios (0.42–0.68, weighted 0.584) to 1.0's five WebKit RSS values
gives an estimated 1.0 WebKit PSS of **~0.73–0.83 GiB** (not measured). Against
1.1's 1172.3 MiB PSS+swapPss, the real WebKit footprint growth is
**~+0.32–0.41 GiB**, which accounts for most of the +476 MiB settled total
footprint difference. The "23 vs 6 lumina processes" in
`comparison-1.0-vs-1.1.md` is also a probe-matching artifact: both systems run
5 WebKitWebProcess + 1 WebKitNetworkProcess; the 1.1 list additionally matched
VBoxClient/VBoxService/ssh-agent/lightdm/Xorg etc.

**Why 1.1's WebKit views are bigger:**

- UI assets are ~4× larger: 686 KB total in 1.1 vs 168 KB in 1.0
  (`lumina.js` 81.2 vs 31.7 KB; CSS 77.3 vs 45.6 KB; desktop.html 44.8 vs
  11.1 KB; overlay.html 65.6 vs 37.5 KB; dock.html 28.5 vs 15.6 KB).
- Every page loads the **full en+ur i18n bundle** via `/api/i18n`
  (`en.json` 141.0 KB + `ur.json` 189.5 KB = 330.5 KB JSON, 2374 keys × 2
  languages) and keeps both catalogues in `TRANSLATIONS`; 1.0 had no i18n
  bundle. Five WebKit processes each parse and hold it.
- Desktop widgets are on by default in 1.1 (`DEFAULTS["widgets"] = True`):
  desktop.html has 101 tags vs 25 in 1.0, and the desktop view polls
  `/api/stats` every 5 s (this is also what writes ~60 KB/h to the audit log).
- The 1.1 idle probe was taken **6 min after the UX verification run**
  (17:07:03–17:10:36Z), which opened Update Centre, Calculator, Store, Files,
  Settings and LibreOffice Calc, switched light→dark theme, changed the
  display to 1366×768, 1920×1080 and 2560×1600, and set `uiScale` 150. The
  shell's WebKit processes still held their post-activity heaps, and 180.7 MiB
  of their pages had already been swapped out. The 1.0 baseline was a fresh
  live session after closing the Welcome app, with no swap.
- The `set_cache_model(DOCUMENT_VIEWER)` tuning is a **no-op on WebKitGTK
  2.54.3**: `set_cache_model` was removed in WebKitGTK 2.46 and the code
  guards it with `hasattr(s, "set_cache_model")` (`src/bin/lumina-shell:112`,
  `src/bin/lumina-app:351`). The comment's "1474 → ~1030 MB" saving is not
  realised on the shipped ISO; only `set_enable_webgl(False)` is active.
- Low-power preset does not help memory: 74.0% used / PSS 1137.4 MiB vs 72.8%
  / 1136.7 MiB balanced (`idle_mem_lowpower.json`). The memory is in WebKit
  processes, not in compositor effects.

---

## 4. The 241 endurance samples

### 4.1 Phase split

The summary's "quiet" phase starts at 18:00Z, but the frame probe re-run
(`frame-balanced.json` generated 18:11:49Z, `frame-lowpower.json` 18:12:22Z)
ran at **18:12–18:14Z inside that window**. Splitting by activity instead:

| Window | Samples | Time (UTC) | Memory start → end (MiB) | Min / max / median | SD | OLS MiB/h (R²) | Theil–Sen MiB/h | MK τ (z) |
|---|---:|---|---:|---|---:|---:|---:|---:|
| Whole run | 241 | 17:14:07–19:14:07 | 1413.3 → 983.2 | 850.1 / 1681.2 / 956.3 | 260.2 | −316.95 (0.501) | −53.83 | −0.134 (−3.09) |
| Early (perf + probes + UX) | 92 | 17:14:07–17:59:38 | 1413.3 → 914.3 | 850.1 / 1681.2 / 1448.8 | 248.2 | −384.28 (0.119) | −59.68 | −0.041 (−0.58) |
| **Quiet (as summarised)** | 149 | 18:00:08–19:14:07 | 914.2 → 983.2 | 905.7 / 987.2 / 951.3 | 19.1 | **+36.77 (0.477)** | +32.19 | +0.487 (+8.82) |
| Pre-frame quiet | 24 | 18:00:08–18:11:38 | 914.2 → 910.9 | 905.7 / 918.0 / 908.9 | 2.8 | −19.83 (0.171) | **−3.23** | **−0.036 (−0.22)** |
| Frame probe | 6 | 18:12:08–18:14:38 | 918.9 → 972.5 | 918.9 / 987.2 / 972.5 | 25.3 | +1171.8 (0.521) | +1151.3 | +0.200 (+0.38) |
| Post-frame decay | 20 | 18:15:08–18:24:38 | 972.5 → 942.3 | 941.8 / 972.5 / 952.9 | 9.4 | −181.33 (0.899) | −172.62 | −0.811 (−4.96) |
| Post-frame all | 119 | 18:15:08–19:14:07 | 972.5 → 983.2 | 940.1 / 983.2 / 952.6 | 9.1 | +16.52 (0.274) | +19.01 | +0.374 (+6.03) |
| Late (after decay) | 99 | 18:25:08–19:14:07 | 942.2 → 983.2 | 940.1 / 983.2 / 952.3 | 9.0 | +30.40 (0.647) | +27.82 | +0.594 (+8.71) |
| Late excl. final 4 min | 90 | 18:25:08–19:09:39 | 942.2 → 956.8 | 940.1 / 972.8 / 951.4 | — | +28.65 (0.601) | +25.84 | +0.551 |
| Last 30 min | 61 | 18:44:08–19:14:07 | 949.0 → 983.2 | 947.2 / 983.2 / 958.6 | 8.0 | +36.46 (0.459) | +31.72 | +0.419 (+4.77) |
| Last 15 min | 31 | 18:59:08–19:14:07 | 968.8 → 983.2 | 956.1 / 983.2 / 963.4 | 6.0 | **−3.22 (0.002)** | **−4.45** | **−0.215 (−1.68)** |

5-minute bin medians (quiet): 910.8, 908.5, 931.3 (frame), 966.3, 950.1,
944.1, 950.1, 948.0, 947.2, 954.2, 950.1, 960.4, 966.5, 963.1, 966.4 MiB.
The late window rises ~22 MiB over 45 min and then plateaus in the last
10 minutes. The series is a staircase (+7–20 MiB steps, −7 MiB drops), not a
monotonic climb; the final sample 983.2 MiB is the top of the band (quiet p95
= 972.5 MiB; last six samples 965.5, 967.2, 971.4, 971.6, 975.0, 983.2).

### 4.2 What the early period contains

The early 92 samples are dominated by activity, not drift: perf suite
17:16–17:21Z, a Firefox/activity burst 17:24–17:39Z (memory 1403 → 1669 MiB,
then −440 MiB at 17:38:38 when it closed), the launch probe re-run
17:43–17:56Z (`launch.json` generated 17:55:53Z; memory peak 1681.2 MiB at
17:45:08Z, FDs peak 9248, 176 processes), and settling to 914.3 MiB at
17:59:38Z. The whole-run OLS −316.95 MiB/h is therefore meaningless as a leak
metric.

### 4.3 The quiet-period slope and the 24 h extrapolation

The +36.77 MiB/h quoted by the external review is the OLS slope over the
18:00–19:14Z window. It is a mixture of:

1. the frame-probe step at 18:12–18:14Z: CPU 24.89 / 30.22 / 18.15%, memory
   918.9 → 943.8 → 987.2 MiB (+62 MiB), processes 141 → 144, FDs 4480 → 4608;
   after the probe process exits (18:15–18:25Z, OLS −181 MiB/h, R² 0.899) the
   level settles at ~942 MiB, i.e. **+33–43 MiB above the 909 MiB pre-frame
   baseline**;
2. a late-window drift of +26–29 MiB/h (18:25–19:09Z) that plateaus in the
   last 10 minutes (last 15 min: −4.5 MiB/h, τ −0.215).

The pre-frame quiet window is flat: 909 ± 2.8 MiB, TS −3.2 MiB/h, τ −0.036.
So the "quiet period" contains two different regimes and a step; a single
linear fit over it is not evidence of a steady leak.

**If +37 MiB/h were sustained linearly for 24 h:** 36.77 × 24 = 882.5 MiB/day;
from 983.2 MiB that reaches 1865.7 MiB (94.5% of 1973.6 MiB) and would cross
the 200 MiB MemAvailable threshold in ~21.5 h — *if there were no swap and no
reclaim*. With the 1973 MiB swapfile, at 19:42Z there were 1172.2 MiB of free
swap; even the late-window +27.8 MiB/h applied linearly for 24 h (+668 MiB)
would either be swapped out (swap ~75% full, ~500 MiB free) or push RAM used
to ~1651 MiB (83.6%) if kept resident. Either way it would **not** exhaust
2 GB RAM within 24 h; swap would fill in ~32–42 h if the drift persisted
linearly.
But the evidence does not support a sustained linear drift: pre-frame is flat,
the last 15 min is flat, and the total footprint (RAM + swap) fell from
1752.6 MiB at 17:16Z to 1604.1 MiB at 19:42Z and 1610 MiB at 20:24Z. A 2 h
run cannot distinguish a slow 20–30 MiB/h heap high-water growth from
swap/GC oscillation; an 8 h+ run with per-process PSS and swap samples is
needed to settle it.

### 4.4 Process, FD, tmp and log signals

- Processes: 140–144 in the quiet window (start 144, end 141), no growth.
- Open FDs: 4480–4640, oscillating in 32-FD steps (WebKit/GTK), no growth
  (start 4608, end 4480).
- `/tmp`: 28.7 MB flat from 17:39Z to the end (start 21.0 MB, end 28.7 MB).
- Log volume (`~/.cache/lumina-shell.log` + crash log + `~/.cache/lumina/audit.log`):
  373.2 → 451.3 KB over 74 min = **+60.2 KB/h** (Theil–Sen). The audit log is
  written per API request (the desktop widgets poll `/api/stats` every 5 s),
  buffered and flushed at 16 lines / 2 s, and capped at 512 KB with one
  rotation (`AUDIT_MAX_BYTES`, `api.py:327`). It is bounded on disk and is not
  a memory leak.
- Background network: median 0 B/sample; occasional 354 B samples (health/
  audit traffic). The only large samples (2.8 / 13.2 / 37.9 MB at 17:36–17:37Z)
  were the leftover Firefox window in the early period.
- Memory vs log correlation in the quiet window is 0.72 (0.80 late), but both
  are monotonic time trends; 60 KB/h of log cannot explain 30 MiB/h of RAM.

---

## 5. Code audit — no clear leak found

Scanned `src/lib/lumina/*.py`, `src/bin/lumina-shell`, `src/bin/lumina-app`,
`src/ui/js/*.js`, `src/ui/*.html` and `src/ui/apps/*.html` for module-level
mutable containers, dynamic-key caches, append-only lists and timers. Every
long-lived container that runs during idle is bounded:

| Container / cache | Bound / cleanup |
|---|---|
| `api._notifs` (notifications) | capped at 60 (`del _notifs[60:]`), persisted |
| clipboard history (`CLIP_MAX`) | 100 entries × 8 KB max, file rewritten atomically |
| `api._AUDIT_BUF` / `audit.log` | flushed at 16 lines or 2 s; file capped 512 KB + 1 rotation |
| `api._WINTHUMB_CACHE` | capped at 64 entries, cleared when full; invalidated on window close |
| `api.STORE_JOBS` | `_prune_store_jobs(keep=50)` |
| `api._proc_cache` | pruned to live PIDs on every `processes()` call |
| `api._rate_state` | timestamps pruned per call; keys are one per-boot token digest + local IP |
| `api.HUB.clients` / `hooks` | SSE client removed in `finally`; one shell hook registered |
| `api._FILE_INDEX`, `_RECENT_CACHE`, `_HOME_INDEX`, `_PLACES_CACHE`, `_AUDIO_CACHE`, `_NET_CACHE`, `_BT_CACHE`, `_GPU_CACHE`, `_LSPCI_CACHE`, `_stats_cache`, `_lang_cache` | single-slot TTL caches, replaced in place |
| `i18n._CACHE` | keyed by `(path, mtime)`; 2 entries in normal use (grows only if catalogue files change) |
| `updates._cache`, `ai_service._models_cache/_status_cache` | single-slot, replaced |
| `ops.OperationManager` | `_order`/`ops` pruned to `max_keep`; state file capped |
| `backup` registry history | capped at 30 entries |
| `lumina-shell.icon_cache` | keyed by `(name, size)`; names restricted by `_icon_name_allowed`, size clamped 16–512 |
| `lumina-shell.apps_cache` / `match` | refreshed every 20 s, rebuilt |
| `lumina-shell._watched` | xid discarded on `window-closed` |
| `lumina-shell._toast_pending` | flushed when the toasts view reports ready (edge: could grow if the toasts view never becomes ready) |
| `lumina-shell` timers (`_wtimer`, `_taskview_timer`, `_perf_timer`, `_crash_source`) | removed/cleared when hidden or replaced |
| `desktop.html` `W.cpuHist` | capped at 40; `W.last`/`W.lastNum` keyed by fixed element ids |
| `toasts.html` `seenNotifs` | capped at 200 (oldest deleted) |
| `overlay.html` containers | `innerHTML = ''` before every render; `actTimer` cleared when panel closes |
| `dock.html` `launching` | deleted after 1.3 s timeout |
| `topbar.html` `trayIcons` | fixed element ids; timers rescheduled/cleared |
| `lumina.js` `springCache` | keyed by preset/opts; only `{preset:'snap'}` is used (1 entry) |
| `lumina.js` `_anims` / `_springs` | removed on finish/cancel; `cancelAll()` clears |
| `lumina.js` `listeners` | fixed event names registered by each page |
| app pages | calculator history 50; performance `hist` 60; taskmgr `hist`/`coreHist` N; settings timers cleared on page change; updates `installPoll` cleared; files `undoStack`/`tabs` and ai-assistant `conversation` are user-driven, not idle |

No unbounded idle cache/dict/list was found, so no code change was made.
Minor hardening candidates (not leaks in normal use, and mostly in files owned
by parallel threads — `api.py` LUMI-83, `ops.py` LUMI-82, UI/i18n
LUMI-95/96/99 — so reported rather than edited): cap `_toast_pending`; bound
`icon_cache`; key `i18n._CACHE` by path only; cap `files.html` `undoStack`.

---

## 6. Answer to the review question

- **Leak?** No evidence of one. Process/FD/tmp/log signals are flat; total
  footprint (RAM + swap) fell from 1752.6 MiB (17:16) to 1604.1 MiB (19:42)
  and 1610 MiB (20:24); the pre-frame quiet window is flat; the late-window
  drift plateaus; the code has no unbounded idle cache. The residual
  late-window +26–29 MiB/h (if real) is small, plateaus, and is most
  consistent with WebKit/JSC heap high-water growth after the frame probe
  and/or swap/GC oscillation; it cannot be attributed without per-process
  samples.
- **Cache?** No — the page cache is *smaller* on 1.1 (594.4 vs 642.7 MiB
  cached; 646 vs 661 MiB buff/cache). Shmem is +59.4 MiB. The "bigger cache"
  claim is not supported by the evidence.
- **Config / measurement?** Mostly yes. The 72.8% figure is a post-UX-run
  snapshot (6 min after the UX run, 2 min into endurance) with 316 MiB already
  swapped out; the 1.0 57.2% figure is a fresh live session with no swap; the
  1.0 PSS total excluded WebKit; the 1.1 installed system has a 1973 MiB
  swapfile that the 1.0 live ISO lacked; the "quiet" window includes the
  frame probe. The real underlying change is a **~+0.47 GiB settled total
  footprint** (1.13 → ~1.60 GiB), held by the five WebKit shell views (bigger
  UI pages, full en+ur i18n bundle in every view, desktop widgets,
  post-activity heap). On the 2 GB VM the kernel absorbs that with swap, so
  RAM-only used% drops to 30–46% while swap holds 800–980 MiB.

---

## 7. Recommendations (follow-ups, not done in this thread)

1. **Fix the measurement before re-judging idle RAM.**
   - Report RAM used, swap used and MemAvailable together (total footprint),
     and measure idle after a settle period (e.g. 10 min after closing apps)
     and on a clean boot, not 6 min after the UX run.
   - Re-measure 1.0 with the fixed PSS probe (include WebKit) or compare RSS
     sums; do not compare 1136.7 MiB against 159.5 MiB.
   - Split the endurance quiet window around the frame probe (18:12–18:14Z)
     and report pre-frame vs post-frame slopes separately; add swap used,
     Cached, Shmem and per-process PSS (top 10) to `tools/endurance.py`
     (keep `SIGNALS` at 11 or update `test-pyramid.py` accordingly).
   - Correct `endurance-summary.md` / `README.md` to note that the frame probe
     re-run is inside the 18:00–19:14Z "quiet" window.
2. **Reduce the 1.1 shell footprint (largest wins first).**
   - Lazy-create the overlay WebKit view on first open instead of at boot:
     it is the largest view (PSS 322.8 + swapPss 40.5 = 363.3 MiB) and is
     hidden at idle. Trade-off: first Start/Control Centre open pays the
     WebKit view creation (~0.5–1 s on llvmpipe); measure before/after.
   - Destroy or suspend the toasts view when no toast is visible (PSS 140.0
     MiB; currently kept for the session after the first notification).
   - Serve only the active language from `/api/i18n/<lang>` (or lazy-load the
     second catalogue on language switch) instead of the 330.5 KB en+ur bundle
     to every view; this cuts parse/heap in all five WebKit processes.
   - Evaluate `WebKitMemoryPressureSettings` on a custom `WebKitWebContext`
     (available since 2.34; `set_cache_model` is gone in 2.46+) with a
     conservative per-process limit (e.g. 256–384 MiB) and VM testing; do not
     ship without measuring frame rate and launch latency.
   - Consider making desktop widgets opt-in or lighter (they add DOM/CSS/JS
     and a 5 s `/api/stats` poll; the audit log growth is their side effect).
3. **Correct the docs/claims.** `set_cache_model(DOCUMENT_VIEWER)` is a no-op
   on WebKitGTK 2.54.3; the "idle RAM −~440 MB" / "1474 → ~1030 MB" figures
   are not realised on the shipped ISO. `comparison-1.0-vs-1.1.md` should not
   compare the 1.0 159.5 MiB PSS total (WebKit excluded) with the 1.1
   1136.7 MiB total, and should note that both run 5 WebKitWebProcess views.

---

## 8. Evidence index

| Claim | Source |
|---|---|
| 1.1 idle memory, PSS, swap, process list | `release/evidence/perf/idle_mem_balanced.json`, `environment-1.1-installed.txt` |
| 1.1 low-power memory | `release/evidence/perf/idle_mem_lowpower.json` |
| 1.0 idle memory, RSS, no swap | `release/evidence/perf/idle_mem_1.0.json`, `environment.txt`, `baseline-1.0-notes.md` |
| 1.0 vs 1.1 comparison and caveats | `release/evidence/perf/comparison-1.0-vs-1.1.md` |
| 241 endurance samples and slopes | `release/evidence/reliability/endurance-2h.json` (recomputed here) |
| Frame probe timing | `release/evidence/perf/frame-balanced.json` (18:11:49Z), `frame-lowpower.json` (18:12:22Z), `frame-summary.md` |
| Launch probe timing | `release/evidence/perf/launch.json` (17:55:53Z) |
| UX run activity | `release/evidence/ux/795b7ae8/ux-evidence.{json,log}` (17:07:03–17:10:36Z) |
| Low-memory test and swap | `release/evidence/reliability/lowmem.json`, `lowmem.log` |
| Sleep/resume and network memory/swap | `release/evidence/reliability/sleep-resume.json`, `net-disconnect.json` |
| Swapfile creation on installed 1.1 | `system/usr/libexec/lumina/lumina-swap-setup`, `system/etc/systemd/system/lumina-swap-setup.service` |
| WebKitGTK 2.54.3 and `set_cache_model` removal | `docs/MOTION-SYSTEM.md`, `CHANGELOG.md` (lines 278–279), `src/bin/lumina-shell:105–113` |
| i18n bundle size | `src/data/i18n/en.json` (140,970 B), `ur.json` (189,529 B) |
| UI asset sizes | `src/ui/**` vs 1.0 archive `LuminaOS-performance/src/ui/**` |
| Bounded caches | `src/lib/lumina/api.py`, `ops.py`, `backup.py`, `i18n.py`, `lens.py`, `updates.py`, `ai_service.py`; `src/bin/lumina-shell`; `src/ui/**` |
