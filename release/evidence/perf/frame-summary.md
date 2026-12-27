# Frame consistency (XDamage frame probe)

Measured on the installed LuminaOS 1.1 system (final ISO 795b7ae8) at 1024x768, 2 vCPU / 2048 MB VirtualBox VM (VBoxSVGA, software rendering). XDamage (XDamageReportNonEmpty) on every top-level window and client child; frame timestamps are X server milliseconds. The terminal window that runs the probe is excluded from the combined shell timeline. A burst is a run of damage events separated by <= 150 ms; the main burst is the longest one for the window that carries the animation.

## balanced profile

| Scenario | Shell combined frames / fps | median / p95 / max interval (ms) | dropped >20 ms / >33 ms | Animating window | Main burst: frames, duration, fps, median / p95 / max (ms) |
|---|---|---|---|---|---|
| start_open_close | 70 / 29.1 | 15 / 111 / 602 | 20 / 10 | Lumina overlay | 6 frames, 166 ms, 30.1 fps, 0 / 147 / 147 |
| control_centre_open_close | 77 / 30.7 | 13.0 / 101 / 812 | 19 / 13 | Lumina overlay | 7 frames, 271 ms, 22.1 fps, 32.5 / 105 / 105 |
| notifications_open_close | 89 / 35.5 | 16.0 / 85 / 470 | 23 / 11 | Lumina overlay | 3 frames, 92 ms, 21.7 fps, 46.0 / 61 / 61 |
| launchpad_open_close | 61 / 21.7 | 10.0 / 156 / 836 | 13 / 10 | Lumina overlay | 5 frames, 185 ms, 21.6 fps, 30.0 / 125 / 125 |
| dock_hover_sweep | 71 / 20.3 | 17.0 / 141 / 297 | 24 / 24 | Lumina dock | 28 frames, 1286 ms, 21.0 fps, 1 / 134 / 141 |
| files_window_open_close | 59 / 17.6 | 15.0 / 231 / 568 | 15 / 12 | File Explorer | 8 frames, 270 ms, 25.9 fps, 2 / 129 / 129 |

## low-power profile

| Scenario | Shell combined frames / fps | median / p95 / max interval (ms) | dropped >20 ms / >33 ms | Animating window | Main burst: frames, duration, fps, median / p95 / max (ms) |
|---|---|---|---|---|---|
| start_open_close | 34 / 14.3 | 21 / 181 / 630 | 17 / 12 | Lumina overlay | 6 frames, 173 ms, 28.9 fps, 1 / 105 / 105 |
| control_centre_open_close | 28 / 11.3 | 26 / 176 / 1073 | 15 / 13 | Lumina overlay | 8 frames, 395 ms, 17.7 fps, 0 / 143 / 143 |
| notifications_open_close | 30 / 13.0 | 16 / 169 / 1283 | 13 / 10 | Lumina overlay | 3 frames, 76 ms, 26.3 fps, 38.0 / 59 / 59 |
| launchpad_open_close | 24 / 9.7 | 59 / 333 / 410 | 17 / 13 | Lumina overlay | 5 frames, 151 ms, 26.5 fps, 29.5 / 92 / 92 |
| dock_hover_sweep | 104 / 28.7 | 17 / 134 / 463 | 32 / 17 | Lumina dock | 106 frames, 1169 ms, 89.8 fps, 1 / 27 / 134 |
| files_window_open_close | 18 / 7.8 | 105 / 354 / 514 | 13 / 12 | File Explorer | 7 frames, 192 ms, 31.2 fps, 8.5 / 136 / 136 |

