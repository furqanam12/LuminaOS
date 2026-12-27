# LuminaBench report

- **Generated:** 2026-12-25T12:19:24-0500
- **Profile:** 1.1-low-power — 1.1 Low-power
- **Machine:** lumina-installtest; Intel(R) Core(TM) i7-7500U CPU @ 2.70GHz; 2 cores; kernel 6.12.122+deb13-amd64
- **Mode:** full

| Benchmark | Measures | Status | Value / notes |
|---|---|---|---|
| BootBench | Boot to usable desktop | pending | Pending — Requires a boot timing harness across a real reboot |
| LoginBench | Authentication to responsive session | pending | Pending — Requires a running LuminaOS desktop session |
| IdleBench | CPU, wakeups, disk and network activity while idle | measured | CPU median 1.0%, p95 5.2%, idle disk write 0.0 B/s |
| MemoryBench | Memory consumption, PSS and wallpaper buffers | measured | totalBytes=2069516288, availableBytes=574844928, usedPercent=72.2 |
| LaunchBench | Cold and warm application initialization | pending | Pending — Requires a running LuminaOS desktop session (pass --api http://127.0.0.1:<port>) |
| FrameBench | Frame consistency and presentation | pending | Pending — Requires a running LuminaOS desktop session |
| FileBench | Folder loading, copying and searching | measured | 100 files: create 5.4 ms, list 0.09 ms; 1000 files: create 142.2 ms, list 0.76 ms; 5000 files: create 499.2 ms, list 8.56 ms |
| SearchBench | Indexing and query response | pending | Pending — Requires a running LuminaOS desktop session |
| BatteryBench | Power consumption on physical laptops | pending | Pending — Requires a physical laptop battery measurement |
| SuspendBench | Sleep and resume reliability | pending | Pending — Requires physical hardware suspend/resume |
| StoreBench | Catalogue and installation behaviour | pending | Pending — Requires a running LuminaOS desktop session |
| StabilityBench | Extended system operation (endurance) | pending | Pending — Requires an endurance run (see tools/endurance.py) |
| RecoveryBench | Failure recovery performance | pending | Pending — Requires a running LuminaOS desktop session |

_Pending values are intentional: a target is a hypothesis until measured on a defined machine._
