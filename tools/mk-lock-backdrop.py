#!/usr/bin/env python3
"""Generate the Aurora lock-screen backdrop from the Aurora wallpaper.

Produces system/usr/share/lumina/lock/aurora-lock.jpg: the Aurora wallpaper
cover-fitted to 1920x1080, softly blurred, slightly darkened and with the
aurora glow kept.  The greeter (system/usr/libexec/lumina/lumina-greeter.py)
paints its blooms, vignette and grain on top of this image.

Usage: python3 tools/mk-lock-backdrop.py   (needs Pillow)
"""

import os
import sys
import tempfile

try:
    from PIL import Image, ImageEnhance, ImageFilter
except ImportError:
    sys.stderr.write("mk-lock-backdrop: Pillow (python3-pil) is required\n")
    sys.exit(2)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src", "ui", "img", "wallpapers", "aurora.jpg")
OUT = os.path.join(ROOT, "system", "usr", "share", "lumina", "lock", "aurora-lock.jpg")


def render(src=SRC, out=OUT):
    with Image.open(src) as source:
        im = source.convert("RGB")
    tw, th = 1920, 1080
    sw, sh = im.size
    sc = max(tw / sw, th / sh)
    nw, nh = int(sw * sc + 0.5), int(sh * sc + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    x = (nw - tw) // 2
    y = (nh - th) // 2
    im = im.crop((x, y, x + tw, y + th))
    im = im.filter(ImageFilter.GaussianBlur(radius=22))
    im = ImageEnhance.Brightness(im).enhance(0.80)
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Contrast(im).enhance(1.04)
    directory = os.path.dirname(os.path.abspath(out))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".lock-", suffix=".jpg", dir=directory)
    os.close(fd)
    try:
        im.save(tmp, "JPEG", quality=86, optimize=True, progressive=True)
        os.replace(tmp, out)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return out


def main():
    out = render()
    print("wrote %s (%d bytes)" % (out, os.path.getsize(out)))


if __name__ == "__main__":
    main()
