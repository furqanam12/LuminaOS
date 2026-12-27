#!/usr/bin/env python3
"""Register the LuminaOS `ur` xkb layout in evdev.xml (idempotent).

Debian's xkb-data ships the Urdu keymaps inside the Pakistan (`pk`) symbols
file and has no `ur` layout entry.  LuminaOS installs a small
/usr/share/X11/xkb/symbols/ur wrapper (include "pk(urd-phonetic)") so
`setxkbmap -layout ur` and `us,ur` work; this script adds the matching
evdev.xml entry so standard layout choosers list "Urdu" too.
"""
import os
import shutil
import sys
import xml.etree.ElementTree as ET

DEFAULT = "/usr/share/X11/xkb/rules/evdev.xml"

UR_BLOCK = """    <layout>
      <configItem>
        <name>ur</name>
        <shortDescription>ur</shortDescription>
        <description>Urdu</description>
        <countryList>
          <iso3166Id>PK</iso3166Id>
        </countryList>
        <languageList>
          <iso639Id>urd</iso639Id>
        </languageList>
      </configItem>
      <variantList/>
    </layout>
"""


def add_ur(path=DEFAULT):
    if not os.path.isfile(path):
        return "missing"
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if "<name>ur</name>" in text:
        return "already"
    # Locate the <layout> block whose configItem name is pk.
    pk = text.find("<name>pk</name>")
    if pk < 0:
        return "no-pk"
    start = text.rfind("<layout>", 0, pk)
    end = text.find("</layout>", pk)
    if start < 0 or end < 0:
        return "no-block"
    end += len("</layout>")
    new_text = text[:end] + "\n" + UR_BLOCK.rstrip("\n") + text[end:]
    try:
        ET.fromstring(new_text)
    except ET.ParseError as e:
        return "invalid: %s" % e
    bak = path + ".bak-lumina"
    if not os.path.exists(bak):
        bak_tmp = bak + ".tmp"
        try:
            shutil.copy2(path, bak_tmp)
            os.replace(bak_tmp, bak)
        except BaseException:
            try:
                os.unlink(bak_tmp)
            except OSError:
                pass
            raise
    tmp = path + ".tmp-lumina"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_text)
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
    return "added"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    res = add_ur(path)
    print("add-xkb-ur: %s (%s)" % (res, path))
    return 0 if res in ("added", "already") else 1


if __name__ == "__main__":
    sys.exit(main())
