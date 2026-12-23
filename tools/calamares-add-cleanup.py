#!/usr/bin/env python3
"""Insert the lumina-cleanup shellprocess instance into Calamares settings.conf.

Pure stdlib text manipulation (Calamares settings.conf is simple YAML). Adds:

  - id: lumina-cleanup
    module: shellprocess
    config: lumina-cleanup.conf

to the end of the `exec:` sequence (which is usually indented under
`sequence:`). Idempotent.
"""
import re
import sys


def patch_settings(text):
    if "lumina-cleanup" in text:
        return text, False
    lines = text.splitlines(keepends=True)
    start = None
    exec_indent = 0
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)exec\s*:\s*(#.*)?$", line.rstrip("\n"))
        if m:
            start = i
            exec_indent = len(m.group(1))
            break
    if start is None:
        if re.search(r"^\s*exec\s*:", text, re.M):
            raise SystemExit("Unsupported inline exec: syntax in settings.conf")
        addition = "\nexec:/n  - id: lumina-cleanup\n    module: shellprocess\n    config: lumina-cleanup.conf\n"
        return text + addition, True

    def indent_of(raw):
        return len(raw) - len(raw.lstrip(" \t"))

    # End of the exec list: next non-empty, non-comment line whose indentation
    # is <= exec_indent (a sibling key such as `branding:`) or EOF.
    end = len(lines)
    for j in range(start + 1, len(lines)):
        raw = lines[j].rstrip("\n")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if indent_of(raw) <= exec_indent:
            end = j
            break

    # Detect indentation used by existing list items (default exec indent + 2).
    item_indent = " " * (exec_indent + 2)
    for k in range(start + 1, end):
        m = re.match(r"^(\s*)-\s", lines[k])
        if m:
            item_indent = m.group(1)
            break
    block = (f"{item_indent}- id: lumina-cleanup\n"
             f"{item_indent}  module: shellprocess\n"
             f"{item_indent}  config: lumina-cleanup.conf\n")
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, block)
    return "".join(lines), True


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/etc/calamares/settings.conf"
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print("calamares-add-cleanup: %s not readable (%s); skipping" % (path, e))
        return 0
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
