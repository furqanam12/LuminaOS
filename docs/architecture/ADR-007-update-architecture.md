# ADR-007-update-architecture — Signed APT repositories and journaled updates

Status: Accepted (2026-12-23)

## Original problem
Updates needed to come from trusted, signed sources and recover cleanly from
interruption without inventing a new package format.

## Options considered
1. Custom package format and updater.
2. Debian APT + signed repository metadata + a journal and `lumina-pkg recover`.

## Decision
Option 2. `lumina-auto-updates.timer` installs daily security updates;
`lumina-pkg` is the sole privileged package helper; the update journal records
state so `/api/update/history` reports `recoveryNeeded` and the UI offers
repair; `tools/build-repo.sh` builds a local repository prototype (signed when
`LUMINA_REPO_GPG_KEY` is set, otherwise explicitly marked UNSIGNED).

## Reasons
Established signing/dependency machinery is stronger than a novel scheme
(Master Plan section 23, Assessment section 8.2).

## Disadvantages
Depends on Debian's APT configuration; signed repository prototype requires a
GPG key outside the repo.

## Evidence
`src/libexec/lumina-pkg`, `tools/build-repo.sh`, `tools/build-manifest.py`,
`tools/verify-release.sh`, `src/ui/apps/updates.html`, `docs/security/UPDATE-AUTHENTICITY.md`.

## Reconsider when
A versioned LuminaOS package repository is deployed with published keys and
tested upgrade paths across releases.
