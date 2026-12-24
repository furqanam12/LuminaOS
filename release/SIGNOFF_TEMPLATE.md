# Release sign-off template

Copy this file and complete it after the 1.1 ISO has been built and tested.

## Build identity

- ISO file:
- ISO SHA-256:
- Source archive SHA-256:
- Build host OS/kernel:
- Build date (UTC):
- Built by:

## VM identity

- Hypervisor and version:
- Guest firmware: BIOS / UEFI
- vCPU:
- RAM:
- Graphics controller and video memory:
- 3D acceleration: on / off
- Disk size:
- Network mode:

## Validation summary

| Area | Result | Evidence / notes |
|---|---|---|
| Build and checksum | Pass / Fail | |
| Live boot | Pass / Fail | |
| Installer | Pass / Fail | |
| Installed boot | Pass / Fail | |
| First-run setup | Pass / Fail | |
| Performance preset | Pass / Fail | |
| Accessibility | Pass / Fail | |
| Command palette | Pass / Fail | |
| File Explorer | Pass / Fail | |
| Notifications | Pass / Fail | |
| Compatibility wizard | Pass / Fail | |
| Benchmark archived | Yes / No | |

## Automated suites

Run `bash tools/run-tests.sh` and record the totals it prints (the `Total:` line and each suite's `Ran N tests` / `JS SUMMARY` line):

- `bash tools/run-tests.sh`: ___ checks passed across ___ suites
- `tools/test-features.py`: ___ passed / ___ run
- `tools/test-installer.py`: ___ passed / ___ run
- `tools/test-performance.py`: ___ passed / ___ run
- `tools/test-performance.js`: ___ passed / ___ run

## Defects

| ID | Severity | Description | Status |
|---|---|---|---|
| | | | |

## Decision

- [ ] Release approved
- [ ] Release approved with accepted limitations
- [ ] Release rejected; fixes required

**Approved by:**  
**Date:**  
**Notes:**
