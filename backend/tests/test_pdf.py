"""Phase 1.5: PDFs print every character a user typed (B4-07, B4-08), legal blocks and rounding (B4-09, B4-14)."""
import io
import unicodedata
from decimal import Decimal

from pypdf import PdfReader

from core.models import CompanySettings, Role
from crmapp.models import Account
from sales.models import Invoice
from sales.pdf import render_document

from .base import BizloopTestCase

ARABIC_NAME = 'شركة النور للتجارة'
LATIN_NAME = 'Dupont <Frères> & Fils'


def pdf_text(data):
    pages = PdfReader(io.BytesIO(data)).pages
    return unicodedata.normalize('NFKC', '\n'.join(p.extract_text() for p in pages))


def pdf_fonts(data):
    names = set()
    for page in PdfReader(io.BytesIO(data)).pages:
        for font in page['/Resources']['/Font'].values():
            names.add(str(font.get_object()['/BaseFont']))
    return names


class PdfTests(BizloopTestCase):
    def setUp(self):
        self.as_(Role.SALES)
        company = CompanySettings.load()
        company.legal_name, company.nif, company.rib = 'Bizloop SARL', '000116001234567', '00799999000123456789'
        company.bank_name, company.tax_exemption_text = 'BNA', 'TVA non applicable'
        company.save()

    def make_invoice(self, name, description, issue=True, **extra):
        acc = Account.objects.create(name=name, nif='99887766')
        lines = [{'description': description, 'quantity': '1.5', 'unit_price': '33.33'},
                 {'description': 'Hébergement', 'quantity': '1.5', 'unit_price': '33.33'}]
        r = self.client.post('/api/invoices/', {'account': acc.pk, 'lines': lines, 'notes': 'a < b && c > d',
                                                **extra}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        if issue:
            self.client.post(f"/api/invoices/{r.data['id']}/issue/")
        return Invoice.objects.get(pk=r.data['id'])

    def test_arabic_client_and_markup_characters_render(self):
        inv = self.make_invoice(ARABIC_NAME, 'Design <logo> & charte', tax_rate='19')
        data = render_document(inv)
        out = pdf_text(data)
        for needle in ('Design <logo> & charte', 'a < b && c > d', 'FACTURE', inv.number, 'NIF : 000116001234567',
                       'NIF : 99887766', 'RIB : 00799999000123456789', 'TVA 19%', 'Arrêtée la présente facture'):
            self.assertIn(needle, out)
        squashed = out.replace(' ', '')
        for letter in ARABIC_NAME.replace(' ', ''):
            self.assertIn(letter, squashed)
        self.assertTrue(any('NotoSansArabic' in f for f in pdf_fonts(data)), pdf_fonts(data))

    def test_latin_markup_name_and_lines_add_up(self):
        inv = self.make_invoice(LATIN_NAME, 'Audit')
        # 1.5 × 33.33 = 49.995 prints as 50,00 twice; the subtotal is 100,00 (not 99,99), so the lines add up.
        self.assertEqual(inv.subtotal, Decimal('100.00'))
        out = pdf_text(render_document(inv))
        self.assertIn(LATIN_NAME, out)
        self.assertIn('TVA non applicable', out)
        self.assertIn('50,00', out)
        self.assertIn('100,00', out)
        self.assertIn('cent dinars algériens', out)

    def test_draft_is_watermarked_and_unnumbered(self):
        inv = self.make_invoice('Client', 'Audit', issue=False)
        out = pdf_text(render_document(inv))
        self.assertIn('BROUILLON', out)
        self.assertIsNone(inv.number)

    def test_issued_invoice_keeps_seller_snapshot(self):
        inv = self.make_invoice('Client', 'Audit')
        company = CompanySettings.load()
        company.legal_name = 'Renamed SPA'
        company.save()
        out = pdf_text(render_document(inv))
        self.assertIn('Bizloop SARL', out)
        self.assertNotIn('Renamed SPA', out)

    def test_english_and_arabic_labels(self):
        inv = self.make_invoice('Client', 'Audit')
        company = CompanySettings.load()
        for lang, needle in (('en', 'INVOICE'), ('ar', 'فاتورة')):
            company.document_language = lang
            company.save()
            out = pdf_text(render_document(inv)).replace(' ', '')
            if lang == 'en':
                self.assertIn(needle, out)
            else:
                for letter in needle:
                    self.assertIn(letter, out)
