# ADR-001-debian-foundation — Debian 13 as the stable base

Status: Accepted (2026-12-23)

## Original problem
LuminaOS needed a maintained kernel, driver stack, security updates and package
manager without taking on a full distribution from scratch.

## Options considered
1. Build a custom Linux kernel and package system.
2. Base on Debian 13 (trixie) with systemd, APT and Calamares.
3. Build on a rolling distribution with untested update cadence.

## Decision
Option 2: Debian 13 (trixie) amd64, GRUB, Plymouth, LightDM, Xfwm4, APT,
Calamares. Lumina Desktop is an independently versioned layer on top.

## Reasons
Debian supplies security updates, firmware, drivers and established signing
mechanisms. Master Plan section 52 explicitly postpones a custom kernel and a
new package manager.

## Disadvantages
LuminaOS inherits Debian's release cadence and must track Debian point releases
and ABI changes.

## Evidence
`build.sh` debootstrap trixie (optional offline apt pool via `ORCHARDOS_POOL`,
default `../orchardos/work/iso/pool` with a sibling `dists/`; the installer
fetches packages online when absent), `packages.list`,
`packaging/build-packages.sh`, `docs/PACKAGING.md`.

## Reconsider when
Debian no longer meets hardware or security maintenance needs, or measured
evidence shows a specific Debian component cannot support a required feature.
