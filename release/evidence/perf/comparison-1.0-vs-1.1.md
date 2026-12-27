# LuminaOS 1.0 baseline vs 1.1 measured performance

All numbers below were measured on real runs, not estimated. The 1.0 baseline was
measured on the published 1.0 release ISO (`E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso`,
sha256 `16a8802f…`) in a live session; the 1.1 numbers were measured on the installed
system from the final 1.1 ISO (sha256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`).

## Machines

| | 1.0 baseline | 1.1 measured |
|---|---|---|
| VM | VirtualBox 7.2.22 `LuminaOS-1.0-Baseline`, live ISO | VirtualBox 7.2.22 `LuminaOS-1.1-InstallTest`, installed to 20 GB VDI (ext4) |
| RAM / vCPU | 2048 MB / 2 | 2048 MB / 2 (the planned 4 GB was not available on the 7.3 GB host) |
| Display | 1024x768, VBoxSVGA 128 MB, llvmpipe software rendering | 1024x768, VBoxSVGA 128 MB, llvmpipe software rendering |
| Host CPU | Intel Core i7-7500U (4 host threads visible to the VM as 2 vCPU) | same |
| Kernel | 6.12.117+deb13-amd64 | 6.12.122+deb13-amd64 |
| Storage under test | live ISO (squashfs + tmpfs overlay, i.e. RAM) | installed ext4 on VDI (host disk) |
| Session | live user `lumina`, auto-login, Welcome app closed | installed user `furqan`, logged in at greeter, first-run wizard closed |

Caveats that matter when reading the table:

- **Storage differs.** 1.0 ran from the live image (tmpfs overlay), 1.1 from the installed
  ext4 disk. FileBench (file creation/listing) is therefore not like-for-like: 1.0 wrote
  to RAM, 1.1 wrote to the virtual disk. The 1.1 run also had the 2 h endurance sampler
  (one `/proc` + API sample every 30 s) and the terminal window open.
- **Memory differs by design.** The 1.1 shell runs more WebKit processes (23 lumina
  processes, PSS 1136.7 MiB including WebKit) than the 1.0 shell (6 processes, 159.5 MiB
  PSS measured; 1.0's probe under-counted WebKit processes because of 15-char `comm`
  truncation, fixed for 1.1).
- **1.1 swap is active.** The installed system has a 1973 MiB swap file; 315 MiB was
  swapped out at the time of the environment snapshot (`environment-1.1-installed.txt`).
- The 1.1 "balanced" run was taken with the settings the installed system booted with
  (`performancePreset: custom`, transparency/shadows/magnify on); the API reports
  `custom` because the saved preset was not one of the named presets. Low-power was
  applied through `POST /api/settings {"performancePreset":"low-power"}` and restored
  to `balanced` afterwards (`settings-before.json`, `settings-lowpower-check.json`,
  `settings-after.json`).

## Results

| Metric | 1.0 default | 1.0 reduced | 1.1 balanced | 1.1 low-power |
|---|---|---|---|---|
| LuminaBench IdleBench CPU median / p95 | 1.0% / 18.2% | 1.0% / 15.8% | 0.0% / 7.1% | 1.0% / 5.2% |
| LuminaBench IdleBench disk write | 0.0 B/s | 0.0 B/s | 0.0 B/s | 0.0 B/s |
| LuminaBench MemoryBench used | 57.5% (avail 880 MB) | 56.6% (avail 898 MB) | 72.7% (avail 566 MB) | 72.2% (avail 575 MB) |
| FileBench 100 files create / list | 3.3 / 0.06 ms | 2.9 / 0.07 ms | 6.3 / 0.08 ms | 5.4 / 0.09 ms |
| FileBench 1000 files create / list | 30.7 / 0.52 ms | 33.8 / 0.62 ms | 67.0 / 0.72 ms | 142.2 / 0.76 ms |
| FileBench 5000 files create / list | 154.9 / 3.17 ms | 184.2 / 2.25 ms | 220.2 / 2.64 ms | 499.2 / 8.56 ms |
| 60 s `/proc/stat` idle CPU median / mean / p95 / max | 0.5% / 3.38% / 30.1% / 39.5% | — | 1.01% / 1.77% / 8.12% / 9.69% | 0.98% / 1.24% / 4.12% / 4.12% |
| API-reported CPU median / p95 | 0.7% / 18.5% | — | 1.4% / 6.3% | 1.1% / 2.7% |
| API latency median / p95 | 4.06 / 5.96 ms | — | 5.12 / 12.79 ms | 6.25 / 11.3 ms |
| Memory used (60 s probe) | 57.2% (1121 MiB) | — | 72.8% (1436 MiB) | 74.0% (1460 MiB) |
| lumina PSS total (incl. WebKit) | 159.5 MiB* | — | 1136.7 MiB | 1137.4 MiB |

\* 1.0 probe listed WebKit processes by truncated `comm` and did not include them in the
total; the 1.1 probe reads full `cmdline` and includes all 23 lumina/WebKit processes.

### 1.1-only measurements (not measured on 1.0)

| Metric | 1.1 balanced | 1.1 low-power |
|---|---|---|
| App launch, request → window mapped (cold / warm) | 0.99–4.62 s / 0.01–4.22 s | not measured |
| App launch, request → process visible | 20–152 ms | not measured |
| Frame consistency, shell combined (6 scenarios) | 17.6–35.5 fps | 7.8–28.7 fps |
| Overlay animation bursts (Start/CC/notifications/launchpad) | 21.6–30.1 fps | 17.7–28.9 fps |
| Dock hover sweep (dock window burst) | 21.0 fps | 89.8 fps |

## Reading

- **Idle CPU improved clearly.** The 1.0 desktop showed periodic 30–39% CPU bursts
  (Xorg ~26%) every ~15 s; the 1.1 installed desktop idles at a 1.0% median with a
  8.1% p95 (balanced) and 4.1% p95 (low-power), with no comparable periodic spikes.
- **Memory footprint grew.** 1.1 uses ~315 MiB more RAM at idle (72.7% vs 57.5% of
  2 GB) and has started swapping (315 MiB). On a 2 GB VM this leaves ~566 MB available;
  the low-memory test (see `release/evidence/reliability/`) exercises that headroom.
- **FileBench is not comparable across the two runs** because 1.0 wrote to tmpfs and
  1.1 to the ext4 VDI; the 1.1 numbers are the honest installed-disk figures.
- **Launch and frame numbers exist only for 1.1**; they are the baseline for future
  comparisons. Frame rates are software-rendered (llvmpipe) in a 2 vCPU VM.
