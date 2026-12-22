#!/usr/bin/env python3
"""pdfclean — remove PDF annotations (Preview markup) by subtype/content/page. Keeps page text + links.
  pdfclean list in.pdf
  pdfclean drop in.pdf out.pdf --subtype FreeText            # drop all free-text notes
  pdfclean drop in.pdf out.pdf --contains "12" --contains "09/29/2026" [--page 1]
Run `pdfclean --help`.
"""
import argparse, sys
from skycom.lanes.pdfio import check_output, write_pdf
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject

def main():
    a=sys.argv[1:]
    if not a or a[0] in ("-h","--help"): print(__doc__); return 0
    if a[0]=="list":
        r=PdfReader(a[1])
        for i,pg in enumerate(r.pages):
            for an in (pg.get("/Annots") or []):
                o=an.get_object(); print(f"p{i} {o.get('/Subtype')} {o.get('/Contents')!r} {[round(float(x)) for x in o.get('/Rect',[])]}")
        return 0
    ap=argparse.ArgumentParser(prog="pdfclean",add_help=False)
    ap.add_argument("cmd", choices=["drop"]); ap.add_argument("src"); ap.add_argument("out")
    ap.add_argument("--subtype", action="append", default=[])
    ap.add_argument("--contains", action="append", default=[])
    ap.add_argument("--page", type=int, default=-1)
    o=ap.parse_args()
    check_output(o.src, o.out)
    if not o.subtype and not o.contains:
        raise ValueError("drop requires --subtype or --contains")
    r=PdfReader(o.src); w=PdfWriter(); w.append(r)
    removed=0
    for i,pg in enumerate(w.pages):
        if o.page>=0 and i!=o.page: continue
        an=pg.get("/Annots")
        if not an: continue
        keep=[]
        for ref in an:
            a_=ref.get_object(); st=str(a_.get("/Subtype","")).lstrip("/"); c=str(a_.get("/Contents","") or "")
            drop = ((not o.subtype or st in [s.lstrip("/") for s in o.subtype]) and
                    (not o.contains or any(t in c for t in o.contains)) and
                    (o.subtype or o.contains))
            if drop: removed+=1
            else: keep.append(ref)
        pg[__import__("pypdf").generic.NameObject("/Annots")]=ArrayObject(keep)
    write_pdf(w, o.src, o.out)
    print(f"removed {removed} annotation(s) -> {o.out}")
    return 0
if __name__=="__main__": sys.exit(main())
