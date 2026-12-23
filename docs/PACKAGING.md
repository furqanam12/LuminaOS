# Lumina Desktop Packaging and Desktop-First Development

**Owner:** Packaging / release subsystem owner
**Review trigger:** new application, new dependency, Debian release change.
**Compliance tests:** `tools/test-stage4.py`, `tools/run-tests.sh`, `packaging/build-packages.sh`

## Two products, one experience (Master Plan section 4)

- **Lumina Desktop** — independently buildable, versioned `.deb` packages that
  can be installed into a development VM and tested by restarting the desktop
  session, without rebuilding an 800 MB ISO for every UI change.
- **LuminaOS** — the complete Debian 13 distribution that includes Lumina
  Desktop, the installer, recovery tools, hardware enablement and release
  integrity. Full-image tests remain mandatory before every release.

## Desktop-first development loop

```
1. packaging/build-packages.sh work/packages         # build .deb packages
2. LUMINA_REPO_GPG_KEY=<key> tools/build-repo.sh      # sign the local repo
3. install packages into the development VM (or copy work/packages/*.deb)
4. restart the desktop session (loginctl terminate-session / relogin)
5. run tools/run-tests.sh + tools/validate-guest.py
6. build the full ISO with sudo bash build.sh only when required
```

## Starter package set (Master Plan section 5.2)

| Package | Contents |
|---|---|
| `lumina-core` | Shared Python platform modules (`src/lib/lumina/*.py`), local API, `lumina-pkg`, Privacy Centre, Operation Manager, Rescue/backup services, polkit policy |
| `lumina-shell` | `lumina-shell`, `lumina-app`, `lumina-ctl`, `lumina-session`, LightDM/Xsession/udev integration |
| `lumina-ui` | Shared CSS/JS components, design tokens, icons, wallpapers and shell surfaces |
| `lumina-apps` | Built-in HTML applications and `.desktop` launchers |
| `lumina-live-config` | Live-session-only hook and config (`2000-lumina`, `lumina.conf`, Calamares cleanup module). **Purged on installed systems** |
| `lumina-desktop` | Metapackage depending on the above plus the daily-driver Debian apps |

Package boundaries follow real ownership and permission differences; do not
split further until an independent upgrade or security boundary justifies it.

## Live vs installed configuration (Master Plan section 6.4)

All live-only state is specified in `src/lib/lumina/live_policy.py` and packaged
in `lumina-live-config`. `lumina-live-cleanup` runs as a Calamares
`shellprocess` inside the installed target; `tools/verify-installed-system.py`
checks the result against the same specification. Installed systems have no
live user, no live sudoers rule, no live autologin, and no automatic sign-in
unless the user explicitly opts in via `/etc/lumina/autologin-user`.

## Signed repository prototype

`tools/build-repo.sh` produces `dists/<suite>/Release`, `Release.gpg` and
`InRelease`, with `Packages`/`Packages.gz` and MD5/SHA256 sums. Without
`LUMINA_REPO_GPG_KEY` it explicitly warns that the repository is UNSIGNED and
must not be added as a trusted apt source. A sample signed-by sources list is
written to `lumina.list.example`.
