#!/usr/bin/env python3
"""Generate LuminaOS app icons (original artwork) as SVG.

Writes to src/ui/img/apps (relative to this script) unless an output directory
is passed as the first argument. The checked-in SVGs are the source of truth:
the generator reproduces them byte-for-byte, including the Aurora logo and the
icons embedded verbatim in RAW.
"""
import os
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "src/ui/img/apps"
OUT.mkdir(parents=True, exist_ok=True)
SQ = "M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z"


def write_atomic(path, text):
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


DEFS = """<defs>
<linearGradient id="dk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3a44"/><stop offset="1" stop-color="#16161c"/></linearGradient>
<linearGradient id="rd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6b8e"/><stop offset="1" stop-color="#d81b4f"/></linearGradient>
<linearGradient id="rd2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff8aa6"/><stop offset="1" stop-color="#e3245c"/></linearGradient>
<linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="bl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ac8fa"/><stop offset="1" stop-color="#2f6bff"/></linearGradient>
<linearGradient id="gr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ee39a"/><stop offset="1" stop-color="#16a34a"/></linearGradient>
<linearGradient id="am" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffd36b"/><stop offset="1" stop-color="#ff8a00"/></linearGradient>
<linearGradient id="vi" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#c58cff"/><stop offset="1" stop-color="#6d3bff"/></linearGradient>
<filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="1.5" stdDeviation="1.4" flood-color="#000" flood-opacity=".35"/></filter>
</defs>"""

# This PC / drive artwork: a monitor showing the Lumina wallpaper and a
# matching disk.  Kept in its own defs block so the other icons do not grow
# gradients they never use.
DRIVE_DEFS = ('<defs>'
    '<linearGradient id="ped" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f6fa"/><stop offset=".55" stop-color="#d8dde6"/><stop offset="1" stop-color="#aab3c2"/></linearGradient>'
    '<linearGradient id="ped2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e4e9f1"/><stop offset="1" stop-color="#96a0b1"/></linearGradient>'
    '<linearGradient id="scr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#42567f"/><stop offset=".55" stop-color="#233250"/><stop offset="1" stop-color="#101a2c"/></linearGradient>'
    '<linearGradient id="aur" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#ff4d73" stop-opacity=".95"/><stop offset=".55" stop-color="#8f5bff" stop-opacity=".4"/><stop offset="1" stop-color="#59c8ff" stop-opacity=".8"/></linearGradient>'
    '<clipPath id="sc"><rect x="14.6" y="16.2" width="34.8" height="22.2" rx="2.8"/></clipPath>'
    '</defs>')

def tile(fill, body):
    return (f'<path d="{SQ}" fill="{fill}"/><path d="{SQ}" fill="url(#gl)"/>'
            f'<path d="{SQ}" fill="none" stroke="#fff" stroke-opacity=".10" stroke-width="1"/>' + body)

# This PC artwork: a sleek all-metal display showing the Aurora wallpaper,
# with its own defs so drive.svg keeps its original gradients.
DISKS_DEFS = '<defs><linearGradient id="ped" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fbfcfe"/><stop offset=".5" stop-color="#dde3ed"/><stop offset="1" stop-color="#a3aec1"/></linearGradient><linearGradient id="ped2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eef2f8"/><stop offset="1" stop-color="#8e9bb0"/></linearGradient><linearGradient id="scr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3d5480"/><stop offset=".55" stop-color="#22314f"/><stop offset="1" stop-color="#0f1829"/></linearGradient><linearGradient id="aur" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#ff4d73" stop-opacity=".95"/><stop offset=".55" stop-color="#8f5bff" stop-opacity=".4"/><stop offset="1" stop-color="#59c8ff" stop-opacity=".8"/></linearGradient><linearGradient id="aur2" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#6d3bff" stop-opacity=".85"/><stop offset=".6" stop-color="#8f5bff" stop-opacity=".45"/><stop offset="1" stop-color="#59c8ff" stop-opacity=".85"/></linearGradient><linearGradient id="aur3" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ff6b9a"/><stop offset=".5" stop-color="#c58cff"/><stop offset="1" stop-color="#59c8ff"/></linearGradient><radialGradient id="glw" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ff5c8a" stop-opacity=".46"/><stop offset=".55" stop-color="#8f5bff" stop-opacity=".2"/><stop offset="1" stop-color="#59c8ff" stop-opacity="0"/></radialGradient><radialGradient id="glw2" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#59c8ff" stop-opacity=".42"/><stop offset="1" stop-color="#59c8ff" stop-opacity="0"/></radialGradient><radialGradient id="gsh" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#000" stop-opacity=".5"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient><clipPath id="sc"><rect x="12" y="13.6" width="40" height="24.2" rx="3"/></clipPath></defs>'

TRASH_DEFS = '<defs><linearGradient id="tin" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6f8fc"/><stop offset=".45" stop-color="#d3dbe7"/><stop offset=".8" stop-color="#a2aec2"/><stop offset="1" stop-color="#8794aa"/></linearGradient><linearGradient id="tinS" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#0b1220" stop-opacity=".34"/><stop offset=".22" stop-color="#0b1220" stop-opacity="0"/><stop offset=".7" stop-color="#0b1220" stop-opacity="0"/><stop offset="1" stop-color="#0b1220" stop-opacity=".38"/></linearGradient><linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#dde4ee"/><stop offset="1" stop-color="#a6b2c5"/></linearGradient><linearGradient id="rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9aa7bb"/><stop offset="1" stop-color="#6e7b91"/></linearGradient><linearGradient id="rc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2fd47a"/><stop offset="1" stop-color="#0e8a48"/></linearGradient><radialGradient id="glw" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#5ee39a" stop-opacity=".26"/><stop offset=".6" stop-color="#59c8ff" stop-opacity=".12"/><stop offset="1" stop-color="#59c8ff" stop-opacity="0"/></radialGradient><radialGradient id="gsh" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient><clipPath id="bc"><path d="M17.2 20.6H46.8L44.4 47.4C44.2 50 42.4 52 39.8 52H24.2C21.6 52 19.8 50 19.6 47.4Z"/></clipPath></defs>'

DISKS_ART = '<ellipse cx="32" cy="29" rx="27" ry="21" fill="url(#glw)"/><ellipse cx="44" cy="20" rx="16" ry="13" fill="url(#glw2)"/><ellipse cx="32" cy="53.4" rx="16" ry="2.8" fill="url(#gsh)"/><g filter="url(#sh)"><path d="M28.4 42.2h7.2l1.5 6.6h-10.2z" fill="url(#ped2)"/><path d="M29.4 42.6h1.4l-1.2 5.8h-1.4z" fill="#fff" opacity=".45"/><rect x="18.6" y="48.2" width="26.8" height="5" rx="2.5" fill="url(#ped2)"/><rect x="20.2" y="48.9" width="23.6" height="1.3" rx=".65" fill="#fff" opacity=".65"/><rect x="20.2" y="51.9" width="23.6" height=".8" rx=".4" fill="#0b1220" opacity=".25"/><rect x="9" y="10.4" width="46" height="32.4" rx="5.6" fill="url(#ped)"/><rect x="9.5" y="10.9" width="45" height="31.4" rx="5.1" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width=".9"/><rect x="9" y="10.4" width="46" height="32.4" rx="5.6" fill="none" stroke="#0b1220" stroke-opacity=".35" stroke-width=".7"/><rect x="12" y="13.6" width="40" height="24.2" rx="3" fill="url(#scr)"/><g clip-path="url(#sc)"><circle cx="20" cy="18.5" r=".45" fill="#fff" opacity=".7"/><circle cx="26.5" cy="16.8" r=".35" fill="#fff" opacity=".55"/><circle cx="43" cy="17.6" r=".4" fill="#fff" opacity=".6"/><circle cx="47.5" cy="21.5" r=".3" fill="#fff" opacity=".5"/><path d="M12 33.6C17.6 27.4 22 34.4 28.4 30.2 34.8 26 39 21.4 52 25.6v12.2H12z" fill="url(#aur2)" opacity=".9"/><path d="M12 35.8C16.4 31.4 20.6 36 26 33.4 31.4 30.8 35.4 27.2 41 28.6 45.4 29.7 48.6 32.2 52 31.4v6.4H12z" fill="url(#aur)" opacity=".95"/><path d="M12 28.8C18 23.2 24.4 30 31 24.2 37 19 43.6 21 52 16.8v-3.4C43.6 17.6 37 15.6 31 20.8 24.4 26.6 18 19.8 12 25.4z" fill="url(#aur3)" opacity=".62"/><path d="M12 27.1C18 21.5 24.4 28.3 31 22.5 37 17.3 43.6 19.3 52 15.1" fill="none" stroke="#ffe0ea" stroke-width=".9" opacity=".6" stroke-linecap="round"/><path d="M12 16a3 3 0 0 1 3-3h17L20.5 37.8H12z" fill="#fff" opacity=".08"/></g><rect x="12" y="13.6" width="40" height="24.2" rx="3" fill="none" stroke="#000" stroke-opacity=".5" stroke-width="1"/><circle cx="32" cy="11.9" r=".75" fill="#2c3648" opacity=".8"/><circle cx="50.6" cy="40.3" r="1.7" fill="#5ee39a" opacity=".3"/><circle cx="50.6" cy="40.3" r=".85" fill="#5ee39a"/></g>'

TRASH_ART = '<ellipse cx="32" cy="35" rx="25" ry="22" fill="url(#glw)"/><ellipse cx="32" cy="53.2" rx="17" ry="3" fill="url(#gsh)"/><g filter="url(#sh)"><path d="M17.2 20.6H46.8L44.4 47.4C44.2 50 42.4 52 39.8 52H24.2C21.6 52 19.8 50 19.6 47.4Z" fill="url(#tin)"/><g clip-path="url(#bc)"><rect x="16" y="20" width="32" height="33" fill="url(#tinS)"/><path d="M21.4 22.5h3.4l2.2 27h-3.6z" fill="#fff" opacity=".3"/><rect x="16" y="20.4" width="32" height="2.6" fill="#0b1220" opacity=".3"/></g><rect x="16.4" y="19.2" width="31.2" height="3.4" rx="1.7" fill="url(#rim)"/><rect x="17.4" y="19.7" width="29.2" height=".9" rx=".45" fill="#fff" opacity=".45"/><path d="M30.96 30.69A6.0 6.0 0 0 1 37.71 34.75" fill="none" stroke="url(#rc)" stroke-width="2.1" stroke-linecap="butt"/><path d="M38.70 37.79L40.08 33.97L35.33 35.52Z" fill="url(#rc)"/><path d="M37.64 38.65A6.0 6.0 0 0 1 30.75 42.47" fill="none" stroke="url(#rc)" stroke-width="2.1" stroke-linecap="butt"/><path d="M27.62 41.80L30.23 44.91L31.27 40.02Z" fill="url(#rc)"/><path d="M27.40 40.46A6.0 6.0 0 0 1 27.54 32.59" fill="none" stroke="url(#rc)" stroke-width="2.1" stroke-linecap="butt"/><path d="M29.68 30.21L25.68 30.91L29.40 34.26Z" fill="url(#rc)"/><rect x="27.2" y="10.4" width="9.6" height="3.8" rx="1.9" fill="url(#lid)"/><rect x="28.6" y="11" width="7" height=".9" rx=".45" fill="#fff" opacity=".8"/><rect x="14.6" y="13.2" width="34.8" height="5.6" rx="2.8" fill="url(#lid)"/><rect x="16.2" y="14" width="31.6" height="1.4" rx=".7" fill="#fff" opacity=".8"/><rect x="16.2" y="17.4" width="31.6" height=".8" rx=".4" fill="#0b1220" opacity=".22"/><rect x="14.6" y="13.2" width="34.8" height="5.6" rx="2.8" fill="none" stroke="#0b1220" stroke-opacity=".3" stroke-width=".6"/></g>'

R = "#ff375f"
ICONS = {
 "files": '<g filter="url(#sh)"><path d="M6 16a5 5 0 0 1 5-5h13l6 6h23a5 5 0 0 1 5 5v4H6z" fill="#c7174a"/>'
          '<path d="M6 22a5 5 0 0 1 5-5h42a5 5 0 0 1 5 5v24a6 6 0 0 1-6 6H12a6 6 0 0 1-6-6z" fill="url(#rd2)"/>'
          '<path d="M6 24h52" stroke="#fff" stroke-opacity=".35" stroke-width="1.2"/></g>',
 "store": tile("url(#rd)", '<path d="M19 24h26l-2 24a3 3 0 0 1-3 3H24a3 3 0 0 1-3-3z" fill="#fff"/>'
          '<path d="M25 25v-4a7 7 0 0 1 14 0v4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'
          f'<path d="M32 30c.8 4 2 5.2 6 6-4 .8-5.2 2-6 6-.8-4-2-5.2-6-6 4-.8 5.2-2 6-6z" fill="{R}"/>'),
 "notepad": '<g filter="url(#sh)"><rect x="12" y="6" width="40" height="52" rx="6" fill="#fbfbfd"/>'
          '<path d="M12 12a6 6 0 0 1 6-6h28a6 6 0 0 1 6 6v5H12z" fill="url(#rd)"/>'
          '<g fill="#9aa0ab"><rect x="19" y="25" width="26" height="2.6" rx="1.3"/><rect x="19" y="32" width="26" height="2.6" rx="1.3"/>'
          '<rect x="19" y="39" width="26" height="2.6" rx="1.3"/><rect x="19" y="46" width="15" height="2.6" rx="1.3"/></g>'
          '<path d="M44 52l9-14 4 3-9 14-5 2z" fill="#f2b84b" stroke="#7a4b00" stroke-width=".8"/></g>',
 "calculator": tile("url(#dk)", ''.join(
          f'<rect x="{x}" y="{y}" width="9" height="9" rx="2.6" fill="{c}"/>'
          for (x, y, c) in [(15,15,"#8e8e98"),(27.5,15,"#8e8e98"),(40,15,R),(15,27.5,"#5b5b66"),(27.5,27.5,"#5b5b66"),
                            (40,27.5,R),(15,40,"#5b5b66"),(27.5,40,"#5b5b66"),(40,40,R)])),
 "settings": tile("url(#dk)", f'<g transform="translate(32 32)" fill="{R}"><path d="M-3.2-17h6.4l1 5.1 3.3 1.4 4.3-2.9 4.5 4.5-2.9 4.3 1.4 3.3 5.1 1v6.4l-5.1 1-1.4 3.3 2.9 4.3-4.5 4.5-4.3-2.9-3.3 1.4-1 5.1h-6.4l-1-5.1-3.3-1.4-4.3 2.9-4.5-4.5 2.9-4.3-1.4-3.3-5.1-1v-6.4l5.1-1 1.4-3.3-2.9-4.3 4.5-4.5 4.3 2.9 3.3-1.4z"/>'
          '<circle r="5.6" fill="#24242c"/></g>'),
 "taskmgr": tile("url(#dk)", '<path d="M14 46h36" stroke="#55555f" stroke-width="2" stroke-linecap="round"/>'
          f'<path d="M14 40l9-9 7 5 9-13 11 6" fill="none" stroke="{R}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>'
          f'<path d="M14 40l9-9 7 5 9-13 11 6V46H14z" fill="{R}" opacity=".18"/>'),
 "terminal": tile("url(#dk)", f'<path d="M17 22l10 9-10 9" fill="none" stroke="{R}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
          '<rect x="31" y="40" width="16" height="4" rx="2" fill="#e8e8ee"/>'),
 "snip": tile("url(#rd)", '<rect x="15" y="17" width="34" height="30" rx="4" fill="none" stroke="#fff" stroke-width="3" stroke-dasharray="5 3.5"/>'
          '<circle cx="24" cy="38" r="4.5" fill="none" stroke="#fff" stroke-width="2.6"/><circle cx="40" cy="38" r="4.5" fill="none" stroke="#fff" stroke-width="2.6"/>'
          '<path d="M27 35l11-12M37 35L26 23" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>'),
 "welcome": tile("url(#dk)", ''.join(f'<circle cx="19" cy="{y}" r="3.3" fill="{R}"/><rect x="26" y="{y-2}" width="20" height="4" rx="2" fill="#e8e8ee"/>' for y in (21, 32, 43))),
 "about": tile("url(#dk)", f'<circle cx="32" cy="32" r="16" fill="none" stroke="{R}" stroke-width="3.4"/><circle cx="32" cy="24.5" r="2.6" fill="#fff"/><rect x="29.8" y="30" width="4.4" height="12" rx="2.2" fill="#fff"/>'),
 "photos": tile("url(#dk)", '<rect x="13" y="16" width="38" height="32" rx="5" fill="#fff" opacity=".1"/>'
          '<circle cx="40" cy="25" r="4.4" fill="url(#am)"/><path d="M14 45l12-14 8 9 5-5 11 10v1a2 2 0 0 1-2 2H16a2 2 0 0 1-2-2z" fill="url(#rd2)"/>'),
 "browser": tile("url(#bl)", '<circle cx="32" cy="32" r="16" fill="none" stroke="#fff" stroke-width="3"/><ellipse cx="32" cy="32" rx="7" ry="16" fill="none" stroke="#fff" stroke-width="2.4"/><path d="M16 32h32M18.5 23h27M18.5 41h27" stroke="#fff" stroke-width="2.2"/>'),
 "android": tile("url(#dk)", '<rect x="22" y="12" width="20" height="40" rx="5" fill="url(#gr)"/><rect x="25" y="17" width="14" height="25" rx="2" fill="#0d3b1f"/><circle cx="32" cy="47" r="2" fill="#0d3b1f"/>'),
 "windows": tile("url(#dk)", f'<g fill="{R}"><rect x="15" y="15" width="15.5" height="15.5" rx="2.5"/><rect x="33.5" y="15" width="15.5" height="15.5" rx="2.5" opacity=".8"/><rect x="15" y="33.5" width="15.5" height="15.5" rx="2.5" opacity=".8"/><rect x="33.5" y="33.5" width="15.5" height="15.5" rx="2.5" opacity=".6"/></g>'),
 "drivers": tile("url(#dk)", '<rect x="20" y="20" width="24" height="24" rx="3" fill="url(#am)"/><rect x="26" y="26" width="12" height="12" rx="1.5" fill="#7a4b00"/>'
          + ''.join(f'<rect x="{x}" y="14" width="2.6" height="6" fill="#ffb84d"/><rect x="{x}" y="44" width="2.6" height="6" fill="#ffb84d"/><rect x="14" y="{x}" width="6" height="2.6" fill="#ffb84d"/><rect x="44" y="{x}" width="6" height="2.6" fill="#ffb84d"/>' for x in (24, 30.7, 37.4))),
 "music": tile("url(#rd)", '<path d="M26 42V20l18-4v22" fill="none" stroke="#fff" stroke-width="3.2" stroke-linejoin="round"/><circle cx="22" cy="42" r="5" fill="#fff"/><circle cx="40" cy="38" r="5" fill="#fff"/>'),
 "video": tile("url(#dk)", f'<circle cx="32" cy="32" r="16" fill="{R}"/><path d="M28 24l12 8-12 8z" fill="#fff"/>'),
 "trash": TRASH_DEFS + tile("url(#dk)", TRASH_ART),
 "disks": DISKS_DEFS + tile("url(#dk)", DISKS_ART),
 "drive": DRIVE_DEFS + tile("url(#dk)", '<g filter="url(#sh)">'
          '<rect x="11.5" y="22" width="41" height="21" rx="4.5" fill="url(#ped)"/>'
          '<rect x="12.05" y="22.55" width="39.9" height="19.9" rx="4" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width=".9"/>'
          '<rect x="29.5" y="25.6" width="18.5" height="8.6" rx="2.2" fill="#fff" opacity=".28"/>'
          '<circle cx="17.2" cy="33.3" r="1.15" fill="#8b95a6"/><circle cx="20.9" cy="33.3" r="1.15" fill="#8b95a6"/>'
          '<circle cx="24.6" cy="33.3" r="1.15" fill="#8b95a6"/>'
          '<circle cx="45.6" cy="34.9" r="1.5" fill="#ff5f7a"/>'
          '<circle cx="45.6" cy="34.9" r="2.5" fill="#ff5f7a" opacity=".25"/>'
          '<rect x="27" y="32.9" width="10" height="2" rx="1" fill="#7f899b" opacity=".55"/>'
          '<path d="M29.4 43h5.2v2.9h-5.2z" fill="url(#ped2)"/>'
          '<rect x="22.6" y="45.4" width="18.8" height="3.4" rx="1.7" fill="url(#ped2)" opacity=".9"/></g>'),
 "launchpad": tile("url(#dk)", ''.join(f'<rect x="{x}" y="{y}" width="10" height="10" rx="3" fill="{c}"/>' for x, y, c in [(15,15,R),(27,15,"#ff9f0a"),(39,15,"#30d158"),(15,27,"#64d2ff"),(27,27,"#bf5af2"),(39,27,"#ffd60a"),(15,39,"#ff6482"),(27,39,"#5e5ce6"),(39,39,"#66d4cf")])),
 # Kali terminal: a shell prompt inside a shield, so it is never mistaken for
 # the plain Terminal icon (they share a dock by default).
 "kali-terminal": tile("url(#dk)", '<path d="M32 9l14 5.2v10.4c0 8.2-5.9 14.6-14 17.4-8.1-2.8-14-9.2-14-17.4V14.2z" fill="#30d158" fill-opacity=".12" stroke="#30d158" stroke-width="2.4" stroke-linejoin="round"/>'
          '<path d="M26 26l5 4.5-5 4.5" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'
          '<rect x="34" y="33" width="8" height="2.8" rx="1.4" fill="#30d158"/>'),
 # Compatibility wizard: the two foreign platforms it bridges.
 "compat": tile("url(#dk)", '<rect x="11" y="13" width="19" height="19" rx="3.4" fill="url(#bl)"/>'
          '<rect x="34" y="13" width="19" height="19" rx="3.4" fill="url(#gr)"/>'
          '<path d="M14 45h36M18 41l-4 4 4 4M46 41l4 4-4 4" fill="none" stroke="#e8e8ee" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'),
 # Installer: download onto a disk.
 "install": tile("url(#dk)", '<path d="M32 13v20M24 27l8 8 8-8" fill="none" stroke="url(#am)" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>'
          '<rect x="14" y="44" width="36" height="6.4" rx="3.2" fill="#e8e8ee"/>'),
 # First-run setup: onboarding finished.
 "setup": tile("url(#dk)", '<circle cx="32" cy="32" r="16" fill="none" stroke="url(#gr)" stroke-width="3.4"/>'
          '<path d="M24 32.6l6 6 11-13" fill="none" stroke="url(#gr)" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>'),
}

# Icons whose checked-in SVG in src/ui/img/apps is the source of truth
# (Aurora logo, AI Assistant, and the app icons added outside this generator).
# Embedded verbatim so a build-time regeneration reproduces them byte-for-byte.
RAW = {
 'ai-assistant': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64"><defs><linearGradient id="grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#c58cff"/><stop offset="1" stop-color="#6d3bff"/></linearGradient><linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs><path d="M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z" fill="url(#grad)"/><path d="M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z" fill="url(#gl)"/><g transform="translate(32 32)"><circle cx="0" cy="-8" r="4" fill="#fff"/><circle cx="-10" cy="6" r="3" fill="#fff"/><circle cx="10" cy="6" r="3" fill="#fff"/><path d="M-6 0c0-3 3-6 6-6s6 3 6 6-3 6-6 6-6-3-6-6z" fill="none" stroke="#fff" stroke-width="2"/><path d="M-8 10q8-6 16 0" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/><path d="M-14-14l4 4M14-14l-4 4M-14 14l4-4M14 14l-4-4" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".6"/></g></svg>\n',
 'logo': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">\n  <defs>\n    <linearGradient id="p1" x1=".06" y1=".06" x2=".92" y2=".92">\n      <stop offset="0" stop-color="#fff0f5"/>\n      <stop offset=".28" stop-color="#ffa8c0"/>\n      <stop offset=".58" stop-color="#ff4775"/>\n      <stop offset=".84" stop-color="#e51b53"/>\n      <stop offset="1" stop-color="#b30f40"/>\n    </linearGradient>\n    <linearGradient id="p2" x1="1" y1=".04" x2=".08" y2=".92">\n      <stop offset="0" stop-color="#ffdbe5"/>\n      <stop offset=".3" stop-color="#ff8aa8"/>\n      <stop offset=".6" stop-color="#f63168"/>\n      <stop offset=".86" stop-color="#d01650"/>\n      <stop offset="1" stop-color="#9f0c38"/>\n    </linearGradient>\n    <linearGradient id="p3" x1=".94" y1=".94" x2=".08" y2=".1">\n      <stop offset="0" stop-color="#ffa9c0"/>\n      <stop offset=".32" stop-color="#f65079"/>\n      <stop offset=".62" stop-color="#d71b51"/>\n      <stop offset=".88" stop-color="#ae0e3c"/>\n      <stop offset="1" stop-color="#86082c"/>\n    </linearGradient>\n    <linearGradient id="p4" x1=".06" y1=".94" x2=".92" y2=".1">\n      <stop offset="0" stop-color="#ffc1d1"/>\n      <stop offset=".3" stop-color="#ff7598"/>\n      <stop offset=".62" stop-color="#e4295e"/>\n      <stop offset=".88" stop-color="#bb1042"/>\n      <stop offset="1" stop-color="#910a32"/>\n    </linearGradient>\n    <radialGradient id="shade" gradientUnits="userSpaceOnUse" cx="32" cy="32" r="36">\n      <stop offset="0" stop-color="#5a0019" stop-opacity=".55"/>\n      <stop offset=".2" stop-color="#7a0322" stop-opacity=".34"/>\n      <stop offset=".45" stop-color="#9c0a30" stop-opacity=".14"/>\n      <stop offset=".72" stop-color="#9c0a30" stop-opacity=".02"/>\n      <stop offset="1" stop-color="#9c0a30" stop-opacity="0"/>\n    </radialGradient>\n    <radialGradient id="core" gradientUnits="userSpaceOnUse" cx="32" cy="32" r="14">\n      <stop offset="0" stop-color="#fffafc" stop-opacity=".92"/>\n      <stop offset=".2" stop-color="#ffe3ec" stop-opacity=".72"/>\n      <stop offset=".42" stop-color="#ff9dba" stop-opacity=".42"/>\n      <stop offset=".66" stop-color="#ff5a83" stop-opacity=".2"/>\n      <stop offset=".86" stop-color="#ff375f" stop-opacity=".05"/>\n      <stop offset="1" stop-color="#ff375f" stop-opacity="0"/>\n    </radialGradient>\n    <radialGradient id="h1" gradientUnits="userSpaceOnUse" cx="13" cy="11.5" r="13.5">\n      <stop offset="0" stop-color="#ffffff" stop-opacity=".52"/>\n      <stop offset=".35" stop-color="#ffffff" stop-opacity=".22"/>\n      <stop offset=".68" stop-color="#ffffff" stop-opacity=".05"/>\n      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>\n    </radialGradient>\n    <radialGradient id="h2" gradientUnits="userSpaceOnUse" cx="51" cy="11.5" r="13">\n      <stop offset="0" stop-color="#ffffff" stop-opacity=".32"/>\n      <stop offset=".4" stop-color="#ffffff" stop-opacity=".11"/>\n      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>\n    </radialGradient>\n    <radialGradient id="h3" gradientUnits="userSpaceOnUse" cx="51" cy="51" r="13">\n      <stop offset="0" stop-color="#ffffff" stop-opacity=".18"/>\n      <stop offset=".4" stop-color="#ffffff" stop-opacity=".06"/>\n      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>\n    </radialGradient>\n    <radialGradient id="h4" gradientUnits="userSpaceOnUse" cx="13" cy="51" r="14">\n      <stop offset="0" stop-color="#ffffff" stop-opacity=".28"/>\n      <stop offset=".4" stop-color="#ffffff" stop-opacity=".1"/>\n      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>\n    </radialGradient>\n    <clipPath id="c1"><path d="M31 31H14C8 31 5 27 5 21.5 5 12 12 5 21.5 5 27 5 31 8 31 14z"/></clipPath>\n    <clipPath id="c2"><path d="M33 31V14c0-6 4-9 9.5-9C52 5 59 12 59 21.5 59 27 56 31 50 31z"/></clipPath>\n    <clipPath id="c3"><path d="M33 33h17c6 0 9 4 9 9.5C59 52 52 59 42.5 59 37 59 33 56 33 50z"/></clipPath>\n    <clipPath id="c4"><path d="M31 33v17c0 6-4 9-9.5 9C12 59 5 52 5 42.5 5 37 8 33 14 33z"/></clipPath>\n  </defs>\n  <g>\n    <path d="M31 31H14C8 31 5 27 5 21.5 5 12 12 5 21.5 5 27 5 31 8 31 14z" fill="url(#p1)"/>\n    <path d="M33 31V14c0-6 4-9 9.5-9C52 5 59 12 59 21.5 59 27 56 31 50 31z" fill="url(#p2)"/>\n    <path d="M33 33h17c6 0 9 4 9 9.5C59 52 52 59 42.5 59 37 59 33 56 33 50z" fill="url(#p3)"/>\n    <path d="M31 33v17c0 6-4 9-9.5 9C12 59 5 52 5 42.5 5 37 8 33 14 33z" fill="url(#p4)"/>\n  </g>\n  <g fill="url(#shade)">\n    <path d="M31 31H14C8 31 5 27 5 21.5 5 12 12 5 21.5 5 27 5 31 8 31 14z"/>\n    <path d="M33 31V14c0-6 4-9 9.5-9C52 5 59 12 59 21.5 59 27 56 31 50 31z"/>\n    <path d="M33 33h17c6 0 9 4 9 9.5C59 52 52 59 42.5 59 37 59 33 56 33 50z"/>\n    <path d="M31 33v17c0 6-4 9-9.5 9C12 59 5 52 5 42.5 5 37 8 33 14 33z"/>\n  </g>\n  <g fill="url(#core)">\n    <path d="M31 31H14C8 31 5 27 5 21.5 5 12 12 5 21.5 5 27 5 31 8 31 14z"/>\n    <path d="M33 31V14c0-6 4-9 9.5-9C52 5 59 12 59 21.5 59 27 56 31 50 31z"/>\n    <path d="M33 33h17c6 0 9 4 9 9.5C59 52 52 59 42.5 59 37 59 33 56 33 50z"/>\n    <path d="M31 33v17c0 6-4 9-9.5 9C12 59 5 52 5 42.5 5 37 8 33 14 33z"/>\n  </g>\n  <g clip-path="url(#c1)"><rect width="64" height="64" fill="url(#h1)"/></g>\n  <g clip-path="url(#c2)"><rect width="64" height="64" fill="url(#h2)"/></g>\n  <g clip-path="url(#c3)"><rect width="64" height="64" fill="url(#h3)"/></g>\n  <g clip-path="url(#c4)"><rect width="64" height="64" fill="url(#h4)"/></g>\n</svg>\n',
 'maintenance': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64"><defs><linearGradient id="grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ac8fa"/><stop offset="1" stop-color="#2f6bff"/></linearGradient></defs><g transform="translate(32 32)"><path d="M-24-18h48v36H-24z" fill="url(#grad)" rx="4"/><path d="M-18-12h36v24h-36z" fill="none" stroke="#fff" stroke-width="2" rx="2"/><circle cx="-8" cy="-2" r="3" fill="#fff"/><circle cx="8" cy="-2" r="3" fill="#fff"/><path d="M-10 8h20" stroke="#fff" stroke-width="2" stroke-linecap="round"/></g></svg>',
 'perf': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">\n  <rect x="3" y="4" width="18" height="13" rx="2.2"/>\n  <path d="M8 20h8M12 17v3"/>\n  <path d="M6.5 13h3l1.8-4 3 7 1.7-3h1.5"/>\n</svg>\n',
 'performance': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64"><defs>\n<linearGradient id="dk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3a44"/><stop offset="1" stop-color="#16161c"/></linearGradient>\n<linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>\n<linearGradient id="gg" x1="15" y1="0" x2="49" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#30d158"/><stop offset=".55" stop-color="#ffd60a"/><stop offset="1" stop-color="#ff453a"/></linearGradient>\n<filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="1.5" stdDeviation="1.4" flood-color="#000" flood-opacity=".35"/></filter>\n</defs><path d="M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z" fill="url(#dk)"/><path d="M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z" fill="url(#gl)"/><path d="M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z" fill="none" stroke="#fff" stroke-opacity=".10" stroke-width="1"/><g filter="url(#sh)"><path d="M15 42a17 17 0 0 1 34 0" fill="none" stroke="#3a3a46" stroke-width="5.5" stroke-linecap="round"/><path d="M15 42a17 17 0 0 1 25.5-14.7" fill="none" stroke="url(#gg)" stroke-width="5.5" stroke-linecap="round"/><line x1="32" y1="42" x2="38.5" y2="31.5" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><circle cx="32" cy="42" r="3.4" fill="#fff"/><circle cx="32" cy="42" r="1.5" fill="#1c1c22"/></g></svg>\n',
 'rescue': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">\n  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff9f0a"/><stop offset="1" stop-color="#ff375f"/></linearGradient></defs>\n  <rect x="4" y="4" width="56" height="56" rx="16" fill="url(#g)"/>\n  <path d="M32 14a18 18 0 1 0 17 24" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>\n  <path d="M49 30v9h-9" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>\n  <path d="M32 22v11l7 4" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>\n</svg>\n',
 'security': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64"><defs><linearGradient id="grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6b8e"/><stop offset="1" stop-color="#d81b4f"/></linearGradient></defs><path d="M32 4c-12 0-22 10-22 22v14l-6 6v2h56v-2l-6-6V26c0-12-10-22-22-22z" fill="url(#grad)"/><path d="M32 8a18 18 0 0 1 18 18v12l4 4v2H10v-2l4-4V26a18 18 0 0 1 18-18z" fill="none" stroke="#fff" stroke-width="2"/></svg>',
 'updates': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">\n  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0a84ff"/><stop offset="1" stop-color="#5e5ce6"/></linearGradient></defs>\n  <rect x="4" y="4" width="56" height="56" rx="16" fill="url(#g)"/>\n  <path d="M32 15v18m0 0l-7-7m7 7l7-7" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>\n  <path d="M17 38v5a5 5 0 0 0 5 5h20a5 5 0 0 0 5-5v-5" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>\n</svg>\n',
}

for name, body in ICONS.items():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'
           + DEFS + body + "</svg>")
    write_atomic(OUT / (name + ".svg"), svg)
for name, svg in RAW.items():
    write_atomic(OUT / (name + ".svg"), svg)
print("wrote", len(ICONS) + len(RAW), "icons to", OUT)
