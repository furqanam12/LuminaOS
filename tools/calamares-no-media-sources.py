#!/usr/bin/env python3
"""Drop the installation-medium apt source steps from Calamares settings.conf.

LuminaOS ships no offline apt pool on the ISO, so Debian's sources-media,
sources-media-unmount and sources-final steps would run `apt-get update`
against a medium without dists/ (failing the install) and again against the
network (failing offline installs). The target already carries the final
/etc/apt/sources.list from the image, so these steps are removed from the
exec sequence. Idempotent; exits non-zero when no exec sequence is found.
"""
import os
import re
import shutil
import sys
import tempfile

DROP = ("sources-media", "sources-media-unmount", "sources-final")
DROP_RE = re.compile(r"^\s*-\s+(%s)\s*(#.*)?$" % "|".join(re.escape(x) for x in DROP))


def strip_settings(text):
    lines = text.splitlines(keepends=True)
    out = []
    changed = False
    in_exec = False
    exec_indent = 0
    found_exec = False
    for line in lines:
        raw = line.rstrip("\r\n")
        if not in_exec:
            m = re.match(r"^(\s*)(?:-\s+)?exec\s*:\s*(#.*)?$", raw)
            if m:
                in_exec = True
                found_exec = True
                exec_indent = len(m.group(1))
            out.append(line)
            continue
        stripped = raw.strip()
        if stripped and not stripped.startswith("#"):
            indent = len(raw) - len(raw.lstrip(" \t"))
            if indent <= exec_indent:
                in_exec = False
            elif DROP_RE.match(raw):
                changed = True
                continue
        out.append(line)
    if not found_exec:
        raise SystemExit("calamares-no-media-sources: no exec: sequence found in settings.conf")
    return "".join(out), changed


def _write_atomic(path, text):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            shutil.copymode(path, tmp)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/etc/calamares/settings.conf"
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print("calamares-no-media-sources: %s not readable (%s)" % (path, e), file=sys.stderr)
        return 1
    new_text, changed = strip_settings(text)
    if changed:
        try:
            _write_atomic(path, new_text)
        except OSError as e:
            print("calamares-no-media-sources: cannot write %s (%s)" % (path, e), file=sys.stderr)
            return 1
        print("calamares-no-media-sources: removed media-source steps from %s" % path)
    else:
        print("calamares-no-media-sources: no media-source steps in %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
