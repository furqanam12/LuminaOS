"""Single specification of everything that belongs only to the live session.

Master Plan section 6.4: do not scatter cleanup commands across the installer.
Maintain ONE documented specification of live-only configuration, remove it in
one place at install time (Calamares shellprocess -> lumina-live-cleanup), and
verify the installed target against this same list.

Pure stdlib; testable on any platform by pointing `check_installed_root()` at a
directory tree that represents an installed root filesystem.
"""
from __future__ import annotations

import os
import re

# (root-relative path, reason it is live-only)
LIVE_ONLY_PATHS = (
    ("etc/lightdm/lightdm.conf.d/55-lumina-live.conf", "Live autologin drop-in (temporary live user)"),
    ("etc/sudoers.d/lumina-live", "Live passwordless lumina-pkg rule (installed systems use polkit auth_admin)"),
    ("etc/sudoers.d/lumina", "Legacy live passwordless lumina-pkg rule"),
    ("etc/live", "live-config configuration directory"),
    ("usr/lib/live/config/2000-lumina", "Live boot hook that creates the demo user"),
    ("usr/share/applications/lumina-install.desktop", "Installer launcher shown only in the live session"),
    ("etc/skel/Desktop/Install LuminaOS.desktop", "Installer shortcut copied into new user desktops"),
    ("home/lumina", "Temporary live user home directory"),
)

# Optional explicit opt-in file for automatic sign-in on an installed system.
# Absent by default: an installed system must ask for a password unless the
# user deliberately enables automatic sign-in (Settings -> Users).
AUTOLOGIN_OPT_IN = "etc/lumina/autologin-user"

# Marker written by lumina-live-cleanup when the installed target was cleaned.
INSTALLED_MARKER = "var/lib/lumina/installed"

LIVE_CONFIG_FILES = (
    "etc/live/config.conf.d/lumina.conf",
)

_USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")


def read_autologin_user(root):
    """Return the explicitly opted-in autologin user for an installed root, or None."""
    p = os.path.join(root, AUTOLOGIN_OPT_IN)
    try:
        with open(p, encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        return None
    if name and _USER_RE.match(name) and name != "lumina":
        return name
    return None


def has_autologin_dropins(root):
    """Return list of LightDM drop-ins on an installed root that still contain autologin."""
    d = os.path.join(root, "etc/lightdm/lightdm.conf.d")
    found = []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return found
    for name in names:
        if not name.endswith(".conf"):
            continue
        try:
            with open(os.path.join(d, name), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if re.search(r"^\s*autologin-user\s*=\s*\S+", text, re.M):
            found.append("etc/lightdm/lightdm.conf.d/" + name)
    return found


def check_installed_root(root):
    """Verify an installed root filesystem has no live-session leftovers.

    Returns {"ok": bool, "violations": [{"path", "reason"}], "autologin": user|None,
             "autologinDropins": [...]}
    """
    if not root:
        return {"ok": False, "violations": [], "autologin": None, "autologinDropins": [],
                "error": "An installed root directory is required"}
    root = os.path.abspath(str(root))
    violations = []
    for rel, reason in LIVE_ONLY_PATHS:
        if os.path.lexists(os.path.join(root, rel)):
            violations.append({"path": rel, "reason": reason})

    autologin = read_autologin_user(root)
    dropins = has_autologin_dropins(root)
    # Autologin is a violation unless the explicit opt-in file names the user.
    if dropins:
        if not autologin:
            violations.append({
                "path": dropins[0],
                "reason": "Automatic sign-in is configured on an installed system without explicit user opt-in",
            })
        else:
            # Drop-ins may only reference the opted-in user, never the live demo account.
            for rel in dropins:
                try:
                    with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                except OSError:
                    continue
                for m in re.finditer(r"^\s*autologin-user\s*=\s*(\S+)", text, re.M):
                    if m.group(1) == "lumina":
                        violations.append({"path": rel, "reason": "Live demo account is still used for autologin"})
                    elif m.group(1) != autologin:
                        violations.append({"path": rel, "reason": "Autologin user does not match the explicit opt-in"})

    # The live demo account must not exist on an installed system.
    passwd = os.path.join(root, "etc/passwd")
    try:
        with open(passwd, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.split(":", 1)[0] == "lumina":
                    violations.append({"path": "etc/passwd", "reason": "Temporary live demo account still exists"})
                    break
    except OSError:
        pass

    return {"ok": not violations, "violations": violations, "autologin": autologin,
            "autologinDropins": dropins}


def describe():
    """Human-readable specification used by docs and diagnostics."""
    return {
        "liveOnly": [{"path": p, "reason": r} for p, r in LIVE_ONLY_PATHS],
        "autologinOptIn": AUTOLOGIN_OPT_IN,
        "installedMarker": INSTALLED_MARKER,
        "policy": ("Installed systems must not keep live accounts, live passwordless sudo rules, "
                   "live autologin drop-ins, the installer launcher, or automatic sign-in unless "
                   "the user explicitly opted in via " + AUTOLOGIN_OPT_IN),
    }
