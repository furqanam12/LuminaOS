#!/usr/bin/env python3
"""Insert the lumina-cleanup shellprocess instance into Calamares settings.conf.

Calamares 3.3 sequences only accept instance keys (strings) in exec/show
lists; custom instances are declared in a top-level `instances:` section.
This adds:

  instances:
  - id: lumina-cleanup
    module: shellprocess
    config: lumina-cleanup.conf

and inserts `shellprocess@lumina-cleanup` into the `exec:` sequence right
before `umount` (the cleanup runs inside the mounted target chroot, so it must
run before the target is unmounted; appended at the end when there is no
umount step). Handles both the indented mapping form (`  exec:` under
`sequence:`) and the column-0 sequence-item form shipped by Debian 13's
calamares-settings-debian (`- exec:` with `  - partition` items). Idempotent;
exits non-zero when no exec sequence can be found instead of writing a broken
file.
"""
import os
import re
import shutil
import sys
import tempfile

INSTANCE_ID = "lumina-cleanup"
INSTANCE_KEY = "shellprocess@" + INSTANCE_ID
INSTANCE_BLOCK = ("instances:\n"
                  "- id: %s\n"
                  "  module: shellprocess\n"
                  "  config: lumina-cleanup.conf\n" % INSTANCE_ID)


def _indent_of(raw):
    return len(raw) - len(raw.lstrip(" \t"))


def _exec_block_end(lines, start, exec_indent):
    for j in range(start + 1, len(lines)):
        raw = lines[j].rstrip("\r\n")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if _indent_of(raw) <= exec_indent:
            return j
    return len(lines)


def _instances_block_end(lines, start):
    for j in range(start + 1, len(lines)):
        raw = lines[j].rstrip("\r\n")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        ind = _indent_of(raw)
        if ind < 0 or (ind == 0 and not raw.lstrip().startswith("- ")):
            return j
    return len(lines)


def _has_instance(lines):
    pattern = re.compile(r"^\s*-\s+id:\s*%s\s*(#.*)?$" % re.escape(INSTANCE_ID))
    return any(pattern.match(line.rstrip("\r\n")) for line in lines)


def _has_exec_item(lines, start, end):
    pattern = re.compile(r"^\s*-\s+%s\s*(#.*)?$" % re.escape(INSTANCE_KEY))
    return any(pattern.match(lines[k].rstrip("\r\n")) for k in range(start + 1, end))


def patch_settings(text):
    lines = text.splitlines(keepends=True)
    start = None
    exec_indent = 0
    for i, line in enumerate(lines):
        stripped = line.rstrip("\r\n")
        m = re.match(r"^(\s*)exec\s*:\s*(#.*)?$", stripped)
        if not m:
            m = re.match(r"^(\s*)-\s+exec\s*:\s*(#.*)?$", stripped)
        if m:
            start = i
            exec_indent = len(m.group(1))
            break
    if start is None:
        if re.search(r"^\s*(?:-\s+)?exec\s*:", text, re.M):
            raise SystemExit("calamares-add-cleanup: unsupported inline exec: syntax in settings.conf")
        raise SystemExit("calamares-add-cleanup: no exec: sequence found in settings.conf")

    end = _exec_block_end(lines, start, exec_indent)
    have_exec = _has_exec_item(lines, start, end)
    have_instance = _has_instance(lines)
    if have_exec and have_instance:
        return text, False

    if not have_exec:
        item_indent = " " * (exec_indent + 2)
        last_item = None
        for k in range(start + 1, end):
            raw = lines[k].rstrip("\r\n")
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            m = re.match(r"^(\s*)-\s", raw)
            if m and last_item is None:
                item_indent = m.group(1)
            last_item = k
        if last_item is None:
            raise SystemExit("calamares-add-cleanup: exec: sequence is empty in settings.conf")

        umount_item = None
        for k in range(start + 1, end):
            if re.match(r"^\s*-\s+umount\s*(#.*)?$", lines[k].rstrip("\r\n")):
                umount_item = k
                break
        insert_at = umount_item if umount_item is not None else last_item + 1
        if insert_at == last_item + 1 and not lines[last_item].endswith("\n"):
            lines[last_item] += "\n"
        lines.insert(insert_at, "%s- %s\n" % (item_indent, INSTANCE_KEY))

    if not have_instance:
        inst_start = None
        inline_empty = None
        for i, line in enumerate(lines):
            raw = line.rstrip("\r\n")
            if re.match(r"^instances\s*:\s*(#.*)?$", raw):
                inst_start = i
                break
            if re.match(r"^instances\s*:\s*\[\s*\]\s*(#.*)?$", raw):
                inline_empty = i
                break
        if inline_empty is not None:
            lines[inline_empty] = "instances:\n"
            inst_start = inline_empty
        if inst_start is not None:
            inst_end = _instances_block_end(lines, inst_start)
            last = None
            inst_indent = ""
            for k in range(inst_start + 1, inst_end):
                raw = lines[k].rstrip("\r\n")
                if not raw.strip() or raw.lstrip().startswith("#"):
                    continue
                m = re.match(r"^(\s*)-\s", raw)
                if m and last is None:
                    inst_indent = m.group(1)
                last = k
            block = ("%s- id: %s\n%s  module: shellprocess\n%s  config: lumina-cleanup.conf\n"
                     % (inst_indent, INSTANCE_ID, inst_indent, inst_indent))
            if last is None:
                lines.insert(inst_start + 1, block)
            else:
                if not lines[last].endswith("\n"):
                    lines[last] += "\n"
                lines.insert(last + 1, block)
        else:
            seq = None
            for i, line in enumerate(lines):
                if re.match(r"^sequence\s*:\s*(#.*)?$", line.rstrip("\r\n")):
                    seq = i
                    break
            block = INSTANCE_BLOCK + "\n"
            if seq is not None:
                lines.insert(seq, block)
            else:
                if lines and not lines[-1].endswith("\n"):
                    lines[-1] += "\n"
                lines.append(block)
    return "".join(lines), True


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
        print("calamares-add-cleanup: %s not readable (%s)" % (path, e), file=sys.stderr)
        return 1
    new_text, changed = patch_settings(text)
    if changed:
        try:
            _write_atomic(path, new_text)
        except OSError as e:
            print("calamares-add-cleanup: cannot write %s (%s)" % (path, e), file=sys.stderr)
            return 1
        print("calamares-add-cleanup: added lumina-cleanup to %s" % path)
    else:
        print("calamares-add-cleanup: already present in %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
