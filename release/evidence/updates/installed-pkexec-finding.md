# Installed-system Store and Update Centre failure: pkexec strips DISPLAY

**Found:** 2026-12-25, runtime UX + update evidence run on the installed system
from ISO `ea06af85…41fb` (gitRevision `900f37a`), VM `LuminaOS-1.1-InstallTest`
(BIOS, 4 GB, 2 vCPU, VBoxSVGA, installed via Calamares offline).

## Symptom

On the installed system (not the live session):

- Lumina Store install / remove jobs fail (`job.state = failed`, dpkg state
  unchanged). Store UI shows "Open / Uninstall" but the job fails.
- Update Centre check and install jobs fail; the update journal records
  `lumina-pkg: refusing pkexec without a desktop session` (exit 13).
- The polkit "Authenticate" dialog appears, the password is accepted, and the
  helper still refuses.

Live session is unaffected because `/etc/sudoers.d/lumina-live` allows
passwordless `sudo -n /usr/libexec/lumina/lumina-pkg`, so `priv_prefix()` never
uses pkexec there.

## Root cause

`src/libexec/lumina-pkg` (lines 56-62) refuses to run under pkexec unless
`XDG_CURRENT_DESKTOP` matches `*Lumina*` or `DISPLAY` / `WAYLAND_DISPLAY` is set:

```sh
if [ -n "${PKEXEC_UID:-}" ]; then
  case "${XDG_CURRENT_DESKTOP:-}" in
    Lumina*|*Lumina*) ;;
    *) [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ] || { echo "lumina-pkg: refusing pkexec without a desktop session"; exit 13; };;
  esac
fi
```

polkit 126 (`pkexec 126-2`, Debian 13) strips `DISPLAY` and `XAUTHORITY` from
the target environment unless the matched policy action carries the
`org.freedesktop.policykit.exec.allow_gui` annotation (non-empty). It also
strips `XDG_CURRENT_DESKTOP`. `system/usr/share/polkit-1/actions/org.luminaos.pkg.policy`
only declared `org.freedesktop.policykit.exec.path`, so every pkexec call to
`lumina-pkg` on an installed system hit the guard and exited 13.

## Fix

Add the documented annotation to `system/usr/share/polkit-1/actions/org.luminaos.pkg.policy`:

```xml
<annotate key="org.freedesktop.policykit.exec.allow_gui">true</annotate>
```

`/usr/libexec/lumina/lumina-pkg` is a regular file (not a symlink), so polkit
126 matches the action and preserves `DISPLAY`/`XAUTHORITY`; the guard then
passes for desktop callers and still refuses pkexec calls from non-desktop
sessions (no DISPLAY). Regression test:
`tools/test-security-policy.py::test_pkg_polkit_action_keeps_display_for_pkexec`.

## Verification on the installed VM (ISO ea06af85 + fixed policy deployed)

The fixed policy file was copied to
`/usr/share/polkit-1/actions/org.luminaos.pkg.policy` on the installed VM
(polkitd reloads actions automatically) and `tools/ux-evidence.py --checks E-02,F-05`
was re-run (`release/evidence/updates/e02-f05-after-policy-fix.json`):

- **E-02 Upgrade workflow — PASS.** Update Centre check job `done` (3 updates:
  `login.defs`, `passwd`, `libzstd1`); install job `done`; 3 packages upgraded:
  - `login.defs` `1:4.17.4-2` → `1:4.17.5-0+deb13u1`
  - `passwd` `1:4.17.4-2` → `1:4.17.5-0+deb13u1`
  - `libzstd1` `1.5.7+dfsg-1` → `1.5.7+dfsg-1+deb13u1`
  Update history: 6 entries (checked / started / done), journal state `done`.
- **F-05 Store installation and removal — PASS.** Mines (`gnome-mines`):
  pre-remove job `done` (dpkg `not-installed`), install job `done`
  (`install ok installed 1:48.1-2+b1`), remove job `done` (`not-installed`),
  restore install job `done` (`install ok installed`).

## Status against the built ISO

The ISO `ea06af85…41fb` does **not** contain this policy fix. On the unmodified
ISO, E-02 and F-05 fail on the installed system (first run:
`release/evidence/ux/ea06af85/ux-evidence.json`).

**Resolved on ISO `795b7ae8…0993` (gitRevision `226bf53`, which includes the
policy fix):** the full `tools/ux-evidence.py` run on the installed system from
that ISO passed all seven checks — E-02 (check job done, 3 updates; install job
done; `login.defs`, `passwd`, `libzstd1` upgraded; journal done), F-05 (Mines
remove/install/remove/restore, all jobs done), F-02, F-08, F-09, F-10, F-11
(`release/evidence/ux/795b7ae8/ux-evidence.json`).
