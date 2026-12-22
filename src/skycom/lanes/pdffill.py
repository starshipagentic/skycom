#!/usr/bin/env python3
"""pdffill — deterministically fill AcroForm PDF fields by name (real form fields, not flat PDFs).
For flat PDFs (no fields) use `pdfstamp` instead. `pdffill fields <pdf>` tells you which kind it is.

  pdffill fields claim.pdf                         # list fields (empty = flat PDF -> use pdfstamp)
  pdffill fill in.pdf out.pdf name="Travis" date="09/29/2026" agree=Yes
Run `pdffill --help`.
"""
import sys
import json

from pypdf import PdfReader, PdfWriter
from pypdf.constants import FieldDictionaryAttributes as FDA
from skycom.lanes.pdfio import check_output, write_pdf


def normalize_values(fields, values):
    normalized = {}
    for name, value in values.items():
        field = fields[name]; kind = field.get('/FT'); flags = int(field.get('/Ff', 0))
        if flags & FDA.FfBits.ReadOnly:
            raise ValueError(f'{name}: field is read-only')
        if kind == '/Btn':
            if flags & FDA.FfBits.Pushbutton:
                raise ValueError(f'{name}: pushbuttons are not fillable values')
            allowed = [str(v) for v in field.get('/_States_', [])]
            value = value if value.startswith('/') else '/' + value
            if value not in allowed:
                raise ValueError(f'{name}: expected one of {json.dumps(allowed)}, got {value!r}')
        elif kind == '/Ch':
            options = field.get('/Opt', [])
            allowed = [str(v[0] if isinstance(v, list) else v) for v in options]
            editable = bool(flags & FDA.FfBits.Combo and flags & FDA.FfBits.Edit)
            if not editable and value not in allowed:
                raise ValueError(f'{name}: expected one of {json.dumps(allowed)}, got {value!r}')
        elif kind != '/Tx':
            raise ValueError(f'{name}: unsupported field type {kind}')
        normalized[name] = value
    return normalized


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return 0
    if a[0] == "fields":
        r = PdfReader(a[1]); f = r.get_fields()
        if not f:
            print("NONE — this is a flat PDF; use pdfstamp to overlay text"); return 0
        for k, v in f.items():
            options = v.get('/Opt') if v.get('/FT') == '/Ch' else v.get('/_States_')
            detail = '\tchoices=' + json.dumps(options) if options is not None else ''
            print(f"{k}\t({v.get('/FT')})\t{v.get('/V','')}{detail}")
        return 0
    if a[0] == "fill":
        src, out = a[1], a[2]
        kv = dict(x.split("=", 1) for x in a[3:])
        check_output(src, out)
        r = PdfReader(src); w = PdfWriter(); w.append(r)
        if not r.get_fields():
            print("this PDF has no form fields; use pdfstamp", file=sys.stderr); return 1
        unknown = set(kv) - set(r.get_fields())
        if unknown:
            raise ValueError("unknown form fields: " + ", ".join(sorted(unknown)))
        if not kv:
            raise ValueError("provide at least one field=value")
        kv = normalize_values(r.get_fields(), kv)
        for page in w.pages:
            w.update_page_form_field_values(page, kv, auto_regenerate=False)
        actual = w.get_fields() or {}
        if any(str(actual.get(name, {}).get('/V', '')) != value for name, value in kv.items()):
            raise ValueError('PDF writer did not retain every requested field value; output not written')
        write_pdf(w, src, out)
        print(f"filled {len(kv)} field(s) -> {out}")
        return 0
    print("unknown command; see --help", file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
