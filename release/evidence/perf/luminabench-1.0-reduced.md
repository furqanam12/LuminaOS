# LuminaBench report

- **Generated:** 2026-12-25T08:49:24+0000
- **Profile:** 1.0-reduced — 1.0 Reduced effects
- **Machine:** luminaos; Intel(R) Core(TM) i7-7500U CPU @ 2.70GHz; 2 cores; kernel 6.12.117+deb13-amd64
- **Mode:** full

| Benchmark | Measures | Status | Value / notes |
|---|---|---|---|
| BootBench | Boot to usable desktop | pending | Pending — Requires a boot timing harness across a real reboot |
| LoginBench | Authentication to responsive session | pending | Pending — Requires a running LuminaOS desktop session |
| IdleBench | CPU, wakeups, disk and network activity while idle | measured | CPU median 1.0%, p95 15.8%, idle disk write 0.0 B/s |
| MemoryBench | Memory consumption, PSS and wallpaper buffers | measured | totalBytes=2069528576, availableBytes=898031616, usedPercent=56.6 |
| LaunchBench | Cold and warm application initialization | pending | Pending — Requires a running LuminaOS desktop session (pass --api http://127.0.0.1:<port>) |
| FrameBench | Frame consistency and presentation | pending | Pending — Requires a running LuminaOS desktop session |
| FileBench | Folder loading, copying and searching | measured | 100 files: create 2.9 ms, list 0.07 ms; 1000 files: create 33.8 ms, list 0.62 ms; 5000 files: create 184.2 ms, list 2.25 ms |
| SearchBench | Indexing and query response | pending | Pending — Requires a running LuminaOS desktop session |
| BatteryBench | Power consumption on physical laptops | pending | Pending — Requires a physical laptop battery measurement |
| SuspendBench | Sleep and resume reliability | pending | Pending — Requires physical hardware suspend/resume |
| StoreBench | Catalogue and installation behaviour | pending | Pending — Requires a running LuminaOS desktop session |
| StabilityBench | Extended system operation (endurance) | pending | Pending — Requires an endurance run (see tools/endurance.py) |
| RecoveryBench | Failure recovery performance | pending | Pending — Requires a running LuminaOS desktop session |

_Pending values are intentional: a target is a hypothesis until measured on a defined machine._
