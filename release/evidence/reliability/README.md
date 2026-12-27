# Reliability evidence (C-10, D-07, D-08, D-09, D-12)

All files are real outputs from runs on the installed LuminaOS 1.1 system
(final ISO sha256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
manifest gitRevision `226bf53`), VM `LuminaOS-1.1-InstallTest`: VirtualBox 7.2.22,
2048 MB RAM, 2 vCPU, VBoxSVGA 128 MB, 1024x768, NAT, installed to a 20 GB ext4 VDI,
logged in as `furqan`. The probes ran inside the desktop session (keyboard-injected
terminal, scripts fetched from a host HTTP server through the NAT gateway 10.0.2.2).

## 2 h endurance run (C-10, D-12) — 17:14:05Z → 19:14:07Z

`tools/endurance.py --duration 7200 --interval 30` (241 samples). Raw: `endurance-2h.json`,
`endurance.log`; digest: `endurance-summary.md` / `.json`.

- Verdict from the tool: `observed` (it never certifies a pass automatically).
- Whole run: memory used 1413.3 → 983.2 MiB (min 850.1, max 1681.2, median 956.3);
  CPU median 1.85%, mean 7.71%, p95 48.23%, max 91.44%; processes 144 → 141 (max 176);
  open FDs 4608 → 4480 (max 9248); /tmp 22.1 → 30.1 MB; Lumina log volume 31 KB → 462 KB.
- The first ~45 min included the performance suite, the launch/frame probes and the UX
  verification run on the same VM (that is where the CPU max 91% and memory max 1681 MiB
  come from). Quiet window 18:00–19:14Z (149 samples): memory 914.2 → 983.2 MiB
  (min 905.7, max 987.2, median 951.3 — an oscillating band, no monotonic climb);
  CPU median 1.63%, mean 2.26%, p95 4.09%, max 30.22%; processes 140–144; FDs 4480–4640.
- Background network per 30 s sample: median 0 bytes; the only large samples (2.8 / 13.2 /
  37.9 MB at 17:36–17:37Z) happened while a leftover Firefox window from the UX run was
  still open; after it was closed the samples stayed at 0.

## Low memory (D-07) — 19:42Z

`lowmem_probe.py` + `memhog.py`: a separate hog process allocated and touched 16 MiB
chunks until MemAvailable dropped below 200 MiB, held the pressure, then released it.
Raw: `lowmem.json`, `lowmem.log`.

- Baseline: MemAvailable 1170.9 MiB (40.7% used), API ok, shell pid 7787, Calculator
  launched in 1256.5 ms.
- Pressure reached: hog allocated 1056 MiB, MemAvailable 196.7 MiB (90.0% used),
  swap used 906.9 MiB.
- Under pressure: MemAvailable 299.7 MiB, API answered (2.0–3.5 ms), lumina-shell alive
  (pid 7787), Calculator launched in 880.5 ms; after the launch the API still answered
  (117.0 / 193.7 ms) and no OOM-kill lines were logged.
- After release: MemAvailable 1364.0 MiB (30.9% used), swap used 1009.5 MiB, API ok,
  shell alive, Calculator launched in 1518.2 ms.
- Verdict: `shellSurvived: true`, `apiAnsweredUnderPressure: true`, `recovered: true`.

## Network disconnection (D-09) — 20:22–20:23Z

The host toggled the VM NIC link (`VBoxManage controlvm LuminaOS-1.1-InstallTest
setlinkstate1 off` / `on`) between three probe phases. Raw: `net_baseline.json`,
`net_offline.json`, `net_reconnect.json` (+ `.log`), merged: `net-disconnect.json`.

| Phase | enp0s3 | curl gateway (10.0.2.2:8765) | curl internet (deb.debian.org) | DNS | API health | Shell pid |
|---|---|---|---|---|---|---|
| baseline | up, carrier 1 | 200 | 200 | resolves | ok (57.2 ms) | 7787 |
| offline (link off) | down, carrier 0 | 000 (fail) | 000 (fail) | fails (rc 2) | ok (30.1 ms) | 7787 |
| reconnect (link on) | up, carrier 1 | 200 | 200 | resolves | ok (33.9 ms) | 7787 |

- Offline: `ip route get 1.1.1.1` → "Network is unreachable"; `/api/net` and `/api/stats`
  still answered; Update Centre check returned gracefully (`ok: true`, count 0, 2.79 s);
  Store opened (`ok: true`), `/api/store` served the local catalogue, the Store window
  mapped and closed; the shell survived (pid 7787) and no crash log was written.
- Reconnect: connectivity, DNS and API restored; Update Centre check ok (2.47 s); Store
  opened and closed again; shell pid unchanged.

## Sleep and resume (D-08) — 20:24–20:26Z

`sleep_probe.py --phase before`, then `POST /api/power {"action":"suspend"}` (the API
locks the session through light-locker and runs `systemctl suspend`), a key press to wake
the guest, the LuminaOS lock screen was shown and unlocked with the account password,
then `sleep_probe.py --phase after`. Raw: `sleep_before.json`, `sleep_after.json`,
`suspend_resp.txt` (`{"ok": true}`), merged: `sleep-resume.json`.

- Before: boot id `be866f25…`, uptime 12227.2 s, shell pid 7787, API ok.
- Suspend: the guest screen went black (suspended); VirtualBox kept `VMState="running"`
  (guest S3 suspend does not change the VM state). A key press woke the guest to the
  LuminaOS lock screen ("Locked", Furqan Amin); the password unlocked it and the desktop
  came back with the terminal intact.
- After: same boot id `be866f25…` (no reboot), uptime 12323.2 s (+96 s), shell pid 7787
  survived, API ok (health 32.7 ms, stats 3.4 ms, settings 2.0 ms), Calculator launched
  after resume in 739.5 ms; swap 980 → 971 MiB used; light-locker and xss-lock still
  running; no shell crash log.
