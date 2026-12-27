# 2 h endurance run (C-10, D-12)

`tools/endurance.py --duration 7200 --interval 30` on the installed LuminaOS 1.1 system (final ISO 795b7ae8), 2048 MB / 2 vCPU VirtualBox VM, started 2026-12-25T17:14:05Z.

- Duration: 7200 s (2.00 h), samples: 241, verdict: `observed`
- Memory used (total - available): start 1413.3 MiB, end 983.2 MiB, min 850.1, max 1681.2, median 956.3; growth -430.1 MiB over the run; linear trend -316.95 MiB/h
- CPU: median 1.85%, mean 7.71%, p95 48.23%, max 91.44%
- Processes: 144 -> 141 (min 140, max 176); open file handles: 4608 -> 4480 (min 4480, max 9248)
- /tmp storage: 22067393 -> 30135472 bytes; Lumina log volume: 31073 -> 462150 bytes
- Background network per 30 s sample: median 0.0 bytes, max 37908732 bytes

## Phase split

The first ~45 min included the performance suite, the launch/frame probes and the UX verification run on the same VM; the quiet window starts at 18:00Z.

| Window | Samples | From-to | Memory start -> end (min-max, median) | CPU median / mean / p95 / max | Processes | FDs |
|---|---|---|---|---|---|---|
| early (with perf/probes) | 92 | 17:14:07Z-17:59:38Z | 1413.3 -> 914.3 MiB (850.1-1681.2, 1448.8) | 5.29% / 16.64% / 64.53% / 91.44% | 141-176 | 4480-9248 |
| quiet | 149 | 18:00:08Z-19:14:07Z | 914.2 -> 983.2 MiB (905.7-987.2, 951.3) | 1.63% / 2.26% / 4.09% / 30.22% | 140-144 | 4480-4640 |

The tool's own verdict is `observed` (it never certifies a pass automatically); the trends above are the human-review input. Raw samples: `endurance-2h.json`.
