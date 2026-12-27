#!/usr/bin/env python3
"""Generate the small sample files shipped in src/data/samples/.

The files let people try the bundled apps offline:
  LuminaOS-Welcome.pdf  - one-page welcome PDF (Evince)
  LuminaOS-Sample.docx  - Word document with heading, text and a table (LibreOffice Writer)
  LuminaOS-Sample.mp4   - five-second 640x360 animated clip (VLC)

Run from anywhere:  python3 tools/gen-samples.py
Requires reportlab, python-docx, Pillow and opencv-python.
"""
import io
import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "data" / "samples"

PDF_NAME = "LuminaOS-Welcome.pdf"
DOCX_NAME = "LuminaOS-Sample.docx"
MP4_NAME = "LuminaOS-Sample.mp4"


def _temp_path(path, suffix):
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=suffix, dir=str(path.parent))
    os.close(fd)
    return tmp


def make_pdf(path):
    from reportlab import rl_config
    rl_config.invariant = 1

    tmp = _temp_path(path, ".pdf")
    try:
        _draw_pdf(tmp)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _draw_pdf(target):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    w, h = A4
    c = canvas.Canvas(str(target), pagesize=A4)
    c.setTitle("Welcome to LuminaOS")
    c.setAuthor("LuminaOS")
    c.setSubject("LuminaOS 1.1 Aurora sample document")

    c.setFillColorRGB(0.09, 0.10, 0.16)
    c.rect(0, h - 150, w, 150, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 30)
    c.drawString(56, h - 82, "Welcome to LuminaOS")
    c.setFont("Helvetica", 13)
    c.setFillColorRGB(0.82, 0.85, 0.95)
    c.drawString(56, h - 108, "Aurora 1.1  |  Your desktop is ready")

    c.setFillColorRGB(0.12, 0.13, 0.18)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(56, h - 200, "Sample PDF")
    c.setFont("Helvetica", 11.5)
    lines = [
        "This file was included so you can try the bundled apps offline.",
        "Open it with Evince, or create and edit documents in LibreOffice Writer.",
        "",
        "More samples in this folder:",
        "  - LuminaOS-Sample.docx  (Word document with a heading and table)",
        "  - LuminaOS-Sample.mp4   (five-second sample video)",
        "",
        "Everything here works without an internet connection.",
        "Open Lumina Store to install more apps when you are online.",
    ]
    y = h - 228
    for line in lines:
        c.drawString(56, y, line)
        y -= 18

    c.setStrokeColorRGB(0.85, 0.86, 0.90)
    c.line(56, 72, w - 56, 72)
    c.setFillColorRGB(0.45, 0.47, 0.55)
    c.setFont("Helvetica", 9.5)
    c.drawString(56, 56, "LuminaOS 1.1 - Aurora")
    c.drawRightString(w - 56, 56, "Sample document")
    c.showPage()
    c.save()


def _write_deterministic_zip(raw, path):
    """Rewrite a zip with fixed timestamps so the generated file is reproducible."""
    tmp = _temp_path(path, ".docx")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as src:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
                for info in sorted(src.infolist(), key=lambda i: i.filename):
                    fixed = zipfile.ZipInfo(info.filename, date_time=(2026, 1, 1, 0, 0, 0))
                    fixed.compress_type = zipfile.ZIP_DEFLATED
                    fixed.external_attr = info.external_attr
                    dst.writestr(fixed, src.read(info.filename))
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def make_docx(path):
    from docx import Document

    doc = Document()
    doc.add_heading("LuminaOS Sample Document", level=0)
    doc.add_paragraph(
        "This Word document is a sample file shipped with LuminaOS so you can try "
        "LibreOffice Writer offline. It has a heading, paragraphs and a small table."
    )
    doc.add_heading("What you can do", level=1)
    doc.add_paragraph(
        "Open this file in LibreOffice Writer, edit the text, and save it again. "
        "Writer reads and writes .docx files without an internet connection."
    )
    doc.add_paragraph(
        "The table below lists a few bundled apps and the kinds of files they open."
    )

    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    headers = ("App", "Purpose", "Sample file type")
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = text
    rows = (
        ("LibreOffice Writer", "Documents and reports", ".docx"),
        ("LibreOffice Calc", "Spreadsheets and budgets", ".xlsx"),
        ("Evince", "Reading PDF files", ".pdf"),
        ("VLC", "Video and audio playback", ".mp4"),
    )
    for row in rows:
        cells = table.add_row().cells
        for cell, text in zip(cells, row):
            cell.text = text

    doc.add_heading("Next steps", level=1)
    doc.add_paragraph(
        "Try the other samples in Documents/Lumina Samples: LuminaOS-Welcome.pdf "
        "and LuminaOS-Sample.mp4. Open Lumina Store when you are online to install "
        "more apps."
    )

    props = doc.core_properties
    props.title = "LuminaOS Sample Document"
    props.author = "LuminaOS"
    props.subject = "LuminaOS 1.1 Aurora sample document"
    props.comments = "Sample Word document shipped with LuminaOS."
    props.last_modified_by = "LuminaOS"
    props.revision = 1
    import datetime
    stamp = datetime.datetime(2026, 1, 1, 0, 0, 0)
    props.created = stamp
    props.modified = stamp

    buf = io.BytesIO()
    doc.save(buf)
    _write_deterministic_zip(buf.getvalue(), path)


def _font(size, bold=False):
    from PIL import ImageFont
    names = (
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_mp4(path):
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw

    width, height, fps, seconds = 640, 360, 24, 5
    frames = fps * seconds
    title_font = _font(46, bold=True)
    sub_font = _font(20)
    small_font = _font(15)

    tmp = _temp_path(path, ".mp4")
    writer = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        writer.release()
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise RuntimeError("OpenCV could not open an mp4v VideoWriter")

    try:
        for i in range(frames):
            t = i / float(frames - 1)
            img = Image.new("RGB", (width, height), (14, 18, 34))
            draw = ImageDraw.Draw(img)

            # Vertical gradient that slowly shifts hue over the clip.
            for y in range(height):
                f = y / float(height - 1)
                r = int(14 + 26 * f + 18 * t)
                g = int(18 + 22 * f + 10 * (1 - t))
                b = int(34 + 58 * f + 24 * t)
                draw.line([(0, y), (width, y)], fill=(min(r, 255), min(g, 255), min(b, 255)))

            # Moving accent orb behind the title.
            cx = int(80 + (width - 160) * (0.5 - 0.5 * np.cos(t * 2 * np.pi)))
            cy = int(height * 0.34 + 26 * np.sin(t * 4 * np.pi))
            for radius, alpha in ((74, 0.16), (52, 0.24), (32, 0.42)):
                overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                od = ImageDraw.Draw(overlay)
                od.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                           fill=(255, 55, 95, int(255 * alpha)))
                img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
            draw = ImageDraw.Draw(img)

            title = "LuminaOS"
            tw = draw.textlength(title, font=title_font)
            draw.text(((width - tw) / 2, 118), title, font=title_font, fill=(255, 255, 255))
            sub = "Sample video  |  Aurora 1.1"
            sw = draw.textlength(sub, font=sub_font)
            draw.text(((width - sw) / 2, 178), sub, font=sub_font, fill=(214, 220, 240))

            # Progress bar and time readout.
            bar_x, bar_y, bar_w, bar_h = 120, 286, width - 240, 6
            draw.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=3,
                                   fill=(70, 76, 104))
            draw.rounded_rectangle([bar_x, bar_y, bar_x + int(bar_w * t), bar_y + bar_h], radius=3,
                                   fill=(255, 55, 95))
            stamp = "0:%02d / 0:%02d" % (int(i / fps), seconds)
            stw = draw.textlength(stamp, font=small_font)
            draw.text(((width - stw) / 2, 304), stamp, font=small_font, fill=(190, 196, 220))

            writer.write(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
        writer.release()
        os.replace(tmp, path)
    except BaseException:
        writer.release()
        raise
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    make_pdf(OUT / PDF_NAME)
    make_docx(OUT / DOCX_NAME)
    make_mp4(OUT / MP4_NAME)
    for name in (PDF_NAME, DOCX_NAME, MP4_NAME):
        p = OUT / name
        print("%s  %d bytes" % (p.relative_to(ROOT), p.stat().st_size))


if __name__ == "__main__":
    main()
