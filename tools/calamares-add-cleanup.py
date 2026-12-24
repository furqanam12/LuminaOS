#!/usr/bin/env python3
"""Insert the lumina-cleanup shellprocess instance into Calamares settings.conf.

Pure stdlib text manipulation (Calamares settings.conf is simple YAML). Adds:

  - id: lumina-cleanup
    module: shellprocess
    config: lumina-cleanup.conf

to the end of the `exec:` sequence. Handles both the indented mapping form
(`  exec:` under `sequence:`) and the column-0 sequence-item form shipped by
Debian 13's calamares-settings-debian (`- exec:` with `  - partition` items).
Idempotent; exits non-zero when no exec sequence can be found instead of
writing a broken file.
"""
import re
import sys


def _indent_of(raw):
    return len(raw) - len(raw.lstrip(" \t"))


def patch_settings(text):
    if "lumina-cleanup" in text:
        return text, False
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

    # End of the exec list: next non-empty, non-comment line whose indentation
    # is <= exec_indent (a sibling key such as `branding:` or the next
    # sequence item `- show:`) or EOF.
    end = len(lines)
    for j in range(start + 1, len(lines)):
        raw = lines[j].rstrip("\r\n")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if _indent_of(raw) <= exec_indent:
            end = j
            break

    # Detect indentation used by existing list items (default exec indent + 2)
    # and the last content line of the block (the end of the last item, which
    # may be a multi-line mapping).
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

    block = (f"{item_indent}- id: lumina-cleanup\n"
             f"{item_indent}  module: shellprocess\n"
             f"{item_indent}  config: lumina-cleanup.conf\n")
    if not lines[last_item].endswith("\n"):
        lines[last_item] += "\n"
    lines.insert(last_item + 1, block)
    return "".join(lines), True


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
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
        print("calamares-add-cleanup: added lumina-cleanup to %s" % path)
    else:
        print("calamares-add-cleanup: already present in %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
