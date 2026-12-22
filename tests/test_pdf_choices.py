import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('pypdf') and importlib.util.find_spec('reportlab'), 'optional PDF extra')
class PDFChoicesTests(unittest.TestCase):
    def setUp(self):
        from reportlab.pdfgen import canvas
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.source=Path(self.temp.name)/'input.pdf';self.output=Path(self.temp.name)/'output.pdf'
        c=canvas.Canvas(str(self.source));c.drawString(50,750,'Choice form')
        c.acroForm.checkbox(name='agree',x=50,y=700)
        c.acroForm.choice(name='speed',x=50,y=640,width=200,height=30,
                         options=['Standard','Express'],value='Standard')
        c.save()

    def fill(self,*values):
        from skycom.lanes import pdffill
        with patch('sys.argv',['pdffill','fill',str(self.source),str(self.output),*values]), contextlib.redirect_stdout(io.StringIO()):
            return pdffill.main()

    def test_invalid_values_preserve_existing_output(self):
        self.output.write_bytes(b'previous output')
        for assignment in ('agree=Banana','speed=Invalid'):
            with self.subTest(assignment=assignment), self.assertRaisesRegex(ValueError,'expected one of'):
                self.fill(assignment)
            self.assertEqual(self.output.read_bytes(),b'previous output')

    def test_checkbox_normalization_and_dropdown_are_saved(self):
        from pypdf import PdfReader
        self.assertEqual(self.fill('agree=Yes','speed=Express'),0)
        reader=PdfReader(self.output);fields=reader.get_fields()
        self.assertEqual(str(fields['agree']['/V']),'/Yes')
        self.assertEqual(str(fields['speed']['/V']),'Express')
        widgets={str(w.get_object()['/T']):w.get_object() for w in reader.pages[0]['/Annots']}
        self.assertEqual(str(widgets['agree']['/AS']),'/Yes')
        self.assertEqual(str(widgets['agree']['/V']),'/Yes')
        self.assertTrue(widgets['speed']['/AP']['/N'])
        self.assertEqual(self.fill('agree=/Off'),0)
        self.assertEqual(str(PdfReader(self.output).get_fields()['agree']['/V']),'/Off')

    def test_choices_are_visible_and_special_fields_are_validated(self):
        from skycom.lanes import pdffill
        from pypdf.constants import FieldDictionaryAttributes as FDA
        with patch('sys.argv',['pdffill','fields',str(self.source)]),contextlib.redirect_stdout(io.StringIO()) as output:
            pdffill.main()
        self.assertIn('/Yes',output.getvalue());self.assertIn('Express',output.getvalue())
        editable={'/FT':'/Ch','/Ff':int(FDA.FfBits.Combo|FDA.FfBits.Edit),'/Opt':['A']}
        self.assertEqual(pdffill.normalize_values({'x':editable},{'x':'custom'}),{'x':'custom'})
        exported={'/FT':'/Ch','/Opt':[['A','Alpha']]}
        self.assertEqual(pdffill.normalize_values({'x':exported},{'x':'A'}),{'x':'A'})
        for field in ({'/FT':'/Sig'}, {'/FT':'/Btn','/Ff':int(FDA.FfBits.Pushbutton)},
                      {'/FT':'/Tx','/Ff':int(FDA.FfBits.ReadOnly)}):
            with self.subTest(field=field),self.assertRaises(ValueError):
                pdffill.normalize_values({'x':field},{'x':'value'})
