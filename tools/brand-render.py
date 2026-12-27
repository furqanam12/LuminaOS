#!/usr/bin/env python3
"""Render the LuminaOS brand artwork shown before the desktop appears.

One composition - "First Light / Aurora" - carries from Plymouth into the
shell: a midnight sky with rose, violet and teal blooms, a jewel mark, the
Inter wordmark, a tracked tagline and a hairline comet track.  Pure Pillow,
so it runs both on the Debian build host (Inter + Pillow are already assumed
there) and on the Windows dev machine for previews.

  python3 tools/brand-render.py --logo build/brand/logo-512.png \
      --inter /usr/share/fonts/opentype/inter --out build/brand

Outputs (under --out):
  plymouth/lumina/bg.png     1920x1080 screen (text, track, footer baked)
  plymouth/lumina/logo.png   mark sprite
  plymouth/lumina/glow.png   pulsing halo sprite
  plymouth/lumina/comet.png  comet sprite for the track
  grub/lumina/background.png 1920x1080 aurora + hero lockup
  grub/lumina/menu_*.png     glass menu panel, 9-slice
  grub/lumina/select_*.png   rose selection pill, 9-slice
"""
import argparse
import math
import os
import random
import sys
import tempfile

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # pragma: no cover
    sys.stderr.write("brand-render: Pillow (python3-pil) is required\n")
    sys.exit(2)

W, H = 1920, 1080
BG_TOP = (7, 7, 13)
BG_MID = (11, 10, 20)
BG_BOT = (7, 7, 12)
ROSE = (255, 66, 112)
VIOLET = (133, 97, 255)
TEAL = (41, 189, 168)
WHITE = (255, 255, 255)
WORD_RGB = (247, 247, 251)
FONTS = {
    "regular": "Inter-Regular.otf",
    "medium": "Inter-Medium.otf",
    "semibold": "Inter-SemiBold.otf",
    "bold": "Inter-Bold.otf",
}


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(round(lerp(a, b, t))) for a, b in zip(c1, c2))


def curve(stops, t):
    """Piecewise-linear lookup over [(offset, value), ...] sorted by offset."""
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        o0, v0 = stops[i]
        o1, v1 = stops[i + 1]
        if t <= o1:
            if o1 <= o0:
                return v1
            return lerp(v0, v1, (t - o0) / (o1 - o0))
    return stops[-1][1]


def bloom(diameter, rgb, stops):
    """A soft radial sprite; stops are (radius fraction, alpha)."""
    diameter = max(2, int(diameter))
    g = Image.radial_gradient("L")  # 0 at centre, 255 at edge
    lut = [int(max(0.0, min(1.0, curve(stops, min(1.0, i / 255.0 * 1.41421356)))) * 255) for i in range(256)]
    g = g.point(lut).resize((diameter, diameter), Image.LANCZOS)
    layer = Image.new("RGBA", (diameter, diameter), rgb + (0,))
    layer.putalpha(g)
    return layer


def paste_center(canvas, layer, cx, cy, alpha=1.0):
    if alpha < 0.999:
        r, g, b, a = layer.split()
        a = a.point(lambda v: int(v * alpha))
        layer = Image.merge("RGBA", (r, g, b, a))
    w, h = layer.size
    x0 = int(round(cx - w / 2.0))
    y0 = int(round(cy - h / 2.0))
    sx0 = max(0, -x0)
    sy0 = max(0, -y0)
    ex = min(w, canvas.size[0] - x0)
    ey = min(h, canvas.size[1] - y0)
    if ex <= sx0 or ey <= sy0:
        return
    canvas.alpha_composite(layer.crop((sx0, sy0, ex, ey)), (x0 + sx0, y0 + sy0))


def sky(W, H, rose_xy=(0.5, 0.42), mark_gain=1.0):
    """Midnight gradient + aurora blooms + vignette + fine grain (RGB)."""
    col = Image.new("RGB", (1, H))
    px = col.load()
    for y in range(H):
        t = y / max(1.0, H - 1.0)
        px[0, y] = mix(BG_TOP, BG_MID, t / 0.52) if t < 0.52 else mix(BG_MID, BG_BOT, (t - 0.52) / 0.48)
    img = col.resize((W, H), Image.BICUBIC).convert("RGBA")

    paste_center(img, bloom(H * 1.30, ROSE, [
        (0.0, 1.0), (0.22, 0.66), (0.48, 0.30), (0.74, 0.09), (1.0, 0.0)]),
                 W * rose_xy[0], H * rose_xy[1], 0.34 * mark_gain)
    paste_center(img, bloom(H * 0.98, VIOLET, [
        (0.0, 1.0), (0.30, 0.42), (0.62, 0.12), (1.0, 0.0)]), W * 0.80, H * 0.09, 0.38)
    paste_center(img, bloom(H * 0.88, TEAL, [
        (0.0, 1.0), (0.30, 0.36), (0.64, 0.10), (1.0, 0.0)]), W * 0.16, H * 0.88, 0.30)

    # vignette
    vd = int(2 * math.hypot(W * 0.5, H * 0.56) * 1.06)
    paste_center(img, bloom(vd, (0, 0, 0), [
        (0.0, 0.0), (0.42, 0.0), (0.72, 0.16), (0.90, 0.38), (1.0, 0.56)]),
                 W * 0.5, H * 0.44, 1.0)

    # fine grain, identical to the UI noise tile
    rnd = random.Random(0x5EED1234)
    tile = Image.new("RGBA", (96, 96))
    tp = tile.load()
    for yy in range(96):
        for xx in range(96):
            a = rnd.randrange(0, 9)
            tp[xx, yy] = (255, 255, 255, a) if rnd.randrange(0, 2) else (0, 0, 0, a)
    r, g, b, a = tile.split()
    a = a.point(lambda v: int(v * 0.55))
    tile = Image.merge("RGBA", (r, g, b, a))
    grain = Image.new("RGBA", (W, H))
    for yy in range(0, H, 96):
        for xx in range(0, W, 96):
            grain.paste(tile, (xx, yy))
    img.alpha_composite(grain)
    return img.convert("RGB")


def font(inter, weight, px):
    path = os.path.join(inter, FONTS[weight])
    try:
        return ImageFont.truetype(path, max(1, int(round(px))))
    except OSError as e:
        raise SystemExit("brand-render: cannot load font %s (%s)" % (path, e))


def text_width(fnt, text, tracking):
    return sum(fnt.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def draw_tracked(draw, text, cx, baseline, fnt, fill, tracking):
    x = cx - text_width(fnt, text, tracking) / 2.0
    for ch in text:
        draw.text((x, baseline), ch, font=fnt, fill=fill, anchor="ls")
        x += fnt.getlength(ch) + tracking


def draw_glow_text(canvas, text, cx, baseline, fnt, tracking, rgb, alpha=0.35, radius=18):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_tracked(d, text, cx, baseline, fnt, rgb + (int(255 * alpha),), tracking)
    layer = layer.filter(ImageFilter.GaussianBlur(radius))
    canvas.alpha_composite(layer)


def layout(H, mark_cy=0.42, word_gap=0.085):
    s = H / 1080.0
    cy = H * mark_cy
    mk = 0.16 * H
    word_base = cy + mk * 0.5 + H * word_gap
    tag_base = word_base + 0.048 * H
    track_y = tag_base + 0.062 * H
    return {
        "s": s, "cx": W * 0.5, "cy": cy, "mk": mk,
        "word_px": 0.036 * H, "word_base": word_base,
        "tag_px": 0.0125 * H, "tag_base": tag_base,
        "track_y": track_y, "track_w": min(0.30 * W, 380.0), "track_h": max(2.0, 2.5 * s),
        "foot_px": max(9.5, 11.0 * s), "foot_base": H - 44.0 * s,
    }


def draw_lockup(img, inter, mark_cy=0.42, word_gap=0.085, word=True, tag=True,
                footer=True, track=False, glow=True):
    """Wordmark, tagline, footer and track over an RGBA canvas."""
    L = layout(H, mark_cy, word_gap)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx = L["cx"]
    if word:
        wf = font(inter, "semibold", L["word_px"])
        tr = 0.012 * L["word_px"]
        if glow:
            draw_glow_text(img, "LuminaOS", cx, L["word_base"], wf, tr, ROSE, 0.30, 16)
        draw_tracked(d, "LuminaOS", cx, L["word_base"], wf, WORD_RGB + (255,), tr)
    if tag:
        tf = font(inter, "regular", L["tag_px"])
        tr = 0.24 * L["tag_px"]
        draw_tracked(d, "STARTING UP", cx, L["tag_base"], tf, WHITE + (107,), tr)
    if track:
        ty = L["track_y"]
        tw = L["track_w"]
        th = L["track_h"]
        d.rounded_rectangle([cx - tw / 2.0, ty - th / 2.0, cx + tw / 2.0, ty + th / 2.0],
                            radius=th / 2.0, fill=WHITE + (20,))
    if footer:
        ff = font(inter, "regular", L["foot_px"])
        draw_tracked(d, "LuminaOS 1.1 · Aurora", cx, L["foot_base"], ff,
                     WHITE + (71,), 0.03 * L["foot_px"])
    img.alpha_composite(layer)
    return L


def load_logo(path, size):
    with Image.open(path) as img:
        return img.convert("RGBA").resize((int(size), int(size)), Image.LANCZOS)


def render_plymouth_bg(inter):
    img = sky(W, H, rose_xy=(0.5, 0.42)).convert("RGBA")
    draw_lockup(img, inter, 0.42, 0.085, word=True, tag=True, footer=True, track=True, glow=True)
    return img.convert("RGB")


def render_grub_bg(inter, logo_path):
    img = sky(W, H, rose_xy=(0.5, 0.30)).convert("RGBA")
    # Halo behind the mark.
    mk = 0.16 * H
    paste_center(img, bloom(mk * 3.0, ROSE, [
        (0.0, 0.90), (0.26, 0.50), (0.56, 0.16), (1.0, 0.0)]), W * 0.5, H * 0.30, 0.42)
    mark = load_logo(logo_path, mk)
    paste_center(img, mark, W * 0.5, H * 0.30, 1.0)
    draw_lockup(img, inter, 0.30, 0.062, word=True, tag=True, footer=False, track=False, glow=True)
    return img.convert("RGB")


def render_comet():
    """A horizontal comet for the baked track: tail fades, bright head right."""
    w, h = 192, 16
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    for x in range(w):
        u = x / (w - 1.0)
        if u < 0.55:
            a = (u / 0.55) ** 1.6 * 0.55
            col = ROSE
        elif u < 0.9:
            k = (u - 0.55) / 0.35
            a = 0.55 + 0.42 * k
            col = mix(ROSE, (255, 150, 176), k)
        else:
            k = (u - 0.9) / 0.10
            a = 0.97 * (1.0 - k) ** 1.2
            col = mix((255, 150, 176), (255, 244, 248), k)
        for y in range(h):
            v = 1.0 - abs((y + 0.5) / h * 2.0 - 1.0)
            aa = int(255 * max(0.0, min(1.0, a * (v ** 1.4))))
            px[x, y] = col + (aa,)
    return img


def render_glow():
    return bloom(512, (255, 74, 118), [
        (0.0, 0.92), (0.26, 0.55), (0.56, 0.18), (1.0, 0.0)])


def render_orbit():
    """70-degree luminous arc (shown in the GRUB/static art only)."""
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ss = 2
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = size * ss / 2.0
    r = size * ss * 0.39
    span = math.radians(70)
    n = 90
    head = -math.pi / 2
    for i in range(n):
        q0, q1 = i / n, (i + 1) / n
        a0 = head - span * q0
        a1 = head - span * q1 - 0.01
        fade = (1.0 - q0) ** 2.0
        col = mix((255, 86, 124), (255, 238, 244), fade)
        alpha = int(255 * (0.06 + 0.90 * fade))
        bbox = [c - r, c - r, c + r, c + r]
        d.arc(bbox, math.degrees(a1), math.degrees(a0), fill=col + (alpha,),
              width=int(max(2, round(size * ss * 0.008))))
    img = big.resize((size, size), Image.LANCZOS)
    return img


def nine_slice(img, parts):
    out = {}
    for name, box in parts.items():
        out[name] = img.crop(box)
    return out


def render_panels(ss=4):
    """Glass menu panel and rose selection pill, 9-slice with 12px corners."""
    tw, th, m = 68, 52, 12
    parts = {
        "nw": (0, 0, m, m), "n": (m, 0, tw - m, m), "ne": (tw - m, 0, tw, m),
        "w": (0, m, m, th - m), "c": (m, m, tw - m, th - m), "e": (tw - m, m, tw, th - m),
        "sw": (0, th - m, m, th), "s": (m, th - m, tw - m, th), "se": (tw - m, th - m, tw, th),
    }
    bw, bh = tw * ss, th * ss
    r = m * ss

    panel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=r, fill=(15, 15, 26, 204),
                        outline=(255, 255, 255, 30), width=ss)
    # soft top inner highlight
    d.rounded_rectangle([ss * 2, ss * 2, bw - ss * 2 - 1, ss * 2 + ss - 1], radius=ss,
                        fill=(255, 255, 255, 14))
    menu_img = panel.resize((tw, th), Image.LANCZOS)

    sel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    grad = Image.new("RGBA", (bw, bh))
    gp = grad.load()
    top, bot = (255, 111, 146), (224, 31, 85)
    for y in range(bh):
        col = mix(top, bot, y / max(1.0, bh - 1.0))
        for x in range(bw):
            gp[x, y] = col + (255,)
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=r, fill=255)
    sel.paste(grad, (0, 0), mask)
    sd = ImageDraw.Draw(sel)
    sd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=r, outline=(255, 255, 255, 56), width=ss)
    sd.rounded_rectangle([ss * 2, ss * 2, bw - ss * 2 - 1, ss * 3 - 1], radius=ss,
                         fill=(255, 255, 255, 38))
    sel_img = sel.resize((tw, th), Image.LANCZOS)
    return (nine_slice(menu_img, parts), nine_slice(sel_img, parts))


def save(img, path):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".brand-", suffix=".png", dir=directory)
    os.close(fd)
    try:
        img.save(tmp, format="PNG", optimize=True)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--logo", default=os.path.join("build", "brand", "logo-512.png"))
    ap.add_argument("--inter", default="/usr/share/fonts/opentype/inter")
    ap.add_argument("--out", default=os.path.join("build", "brand"))
    ap.add_argument("--only", choices=("all", "plymouth", "grub"), default="all")
    args = ap.parse_args()

    if not os.path.isdir(args.inter):
        sys.stderr.write("brand-render: Inter font folder not found: %s\n" % args.inter)
        sys.exit(2)
    if args.only in ("all", "grub") and not os.path.isfile(args.logo):
        sys.stderr.write("brand-render: logo PNG not found: %s\n" % args.logo)
        sys.exit(2)

    if args.only in ("all", "plymouth"):
        d = os.path.join(args.out, "plymouth", "lumina")
        save(render_plymouth_bg(args.inter), os.path.join(d, "bg.png"))
        if os.path.isfile(args.logo):
            save(load_logo(args.logo, 512), os.path.join(d, "logo.png"))
        save(render_glow(), os.path.join(d, "glow.png"))
        save(render_comet(), os.path.join(d, "comet.png"))
        print("plymouth artwork -> " + d)
    if args.only in ("all", "grub"):
        d = os.path.join(args.out, "grub", "lumina")
        save(render_grub_bg(args.inter, args.logo), os.path.join(d, "background.png"))
        menu, sel = render_panels()
        for name, part in menu.items():
            save(part, os.path.join(d, "menu_%s.png" % name))
        for name, part in sel.items():
            save(part, os.path.join(d, "select_%s.png" % name))
        print("grub artwork -> " + d)


if __name__ == "__main__":
    main()
