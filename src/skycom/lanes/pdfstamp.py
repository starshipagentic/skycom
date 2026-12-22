#!/usr/bin/env python3
"""pdfstamp — deterministically place text or an image (date, name, signature) onto a FLAT pdf.

Coordinates are PDF points, origin bottom-left. Find anchors first with `pdfstamp anchors <pdf>`
(it prints every word with x/y), then stamp by absolute x/y or relative to an anchor word.

  pdfstamp anchors claim.pdf
  pdfstamp text claim.pdf out.pdf --page 1 --x 295 --y 500 --size 12 "09/29/2026"
  pdfstamp text claim.pdf out.pdf --anchor "Date" --page 1 --dx 5 --dy 8 --size 12 "09/29/2026"
  pdfstamp image claim.pdf out.pdf --page 1 --x 110 --y 505 --w 120 sig.png

Run `pdfstamp --help`.
"""
import argparse
import io
import re
import sys
from skycom.lanes.pdfio import check_output, write_pdf

HELP = __doc__


def anchors(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            print(f"# page {i}  {round(page.width)}x{round(page.height)} pts (y from bottom)")
            for w in page.extract_words():
                y = round(page.height - w["top"])          # convert top-origin to pdf bottom-origin
                print(f"  p{i} x={round(w['x0'])} y={y} '{w['text']}'")


def find_anchor(path, page, text):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        pg = pdf.pages[page]
        matches = [w for w in pg.extract_words() if text.lower() in w["text"].lower()]
        if len(matches) > 1:
            raise ValueError("anchor matches multiple words; choose a unique anchor or explicit coordinates")
        if matches:
            w = matches[0]
            return float(w["x0"]), float(pg.height - w["top"]), float(pg.height)
    return None


def overlay(path, out, page_i, x, y, size, text=None, image=None, w=120, font="Helvetica"):
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    check_output(path, out)
    reader = PdfReader(path)
    pg = reader.pages[page_i]
    W, H = float(pg.mediabox.width), float(pg.mediabox.height)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    if text is not None:
        c.setFont(font, size)
        c.drawString(x, y, text)
    if image is not None:
        from reportlab.lib.utils import ImageReader
        img = ImageReader(image)
        iw, ih = img.getSize()
        c.drawImage(img, x, y, width=w, height=w * ih / iw, mask="auto")
    c.save()
    buf.seek(0)
    stamp = PdfReader(buf).pages[0]
    writer = PdfWriter()
    for i, p in enumerate(reader.pages):
        if i == page_i:
            p.merge_page(stamp)
        writer.add_page(p)
    write_pdf(writer, path, out)
    print(f"stamped {'text '+repr(text) if text else 'image '+str(image)} on page {page_i} at ({x:.0f},{y:.0f}) size {size} -> {out}")


def main():
    if len(sys.argv) == 1 or sys.argv[1] in ("-h", "--help"):
        print(HELP)
        return 0
    ap = argparse.ArgumentParser(prog="pdfstamp", add_help=False)
    ap.add_argument("cmd", choices=["anchors", "text", "image"])
    ap.add_argument("pdf")
    ap.add_argument("out", nargs="?")
    ap.add_argument("value", nargs="?")
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--x", type=float)
    ap.add_argument("--y", type=float)
    ap.add_argument("--anchor")
    ap.add_argument("--dx", type=float, default=0)
    ap.add_argument("--dy", type=float, default=0)
    ap.add_argument("--size", type=float, default=12)
    ap.add_argument("--w", type=float, default=120)
    ap.add_argument("--font", default="Helvetica")
    a = ap.parse_args()
    if a.cmd == "anchors":
        return anchors(a.pdf)
    if not a.out:
        print("need OUT path", file=sys.stderr)
        return 2
    if a.value is None:
        raise ValueError("provide text or an image path")
    x, y = a.x, a.y
    if a.anchor:
        hit = find_anchor(a.pdf, a.page, a.anchor)
        if not hit:
            print(f"anchor {a.anchor!r} not found on page {a.page}", file=sys.stderr)
            return 1
        x, y = hit[0] + a.dx, hit[1] + a.dy
    if x is None or y is None:
        print("need --x/--y or --anchor", file=sys.stderr)
        return 2
    if a.cmd == "text":
        overlay(a.pdf, a.out, a.page, x, y, a.size, text=a.value, font=a.font)
    else:
        overlay(a.pdf, a.out, a.page, x, y, a.size, image=a.value, w=a.w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
