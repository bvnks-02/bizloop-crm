"""Quote, invoice and credit-note PDFs (reportlab, no external services). Audit B4-07, B4-08, B4-09, B4-14, V1-14.

- Every user string goes through `text()`: XML-escaped (reportlab Paragraph parses markup), Arabic reshaped and
  put in visual order, and Arabic runs set in Noto Sans Arabic (Noto Sans has no Arabic glyphs).
- Labels in the company's document language (French by default, Arabic or English).
- Seller and buyer blocks come from the invoice's snapshots taken at issue, so a later change to the company
  settings or the client record never rewrites an issued invoice.
"""
import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.formatting import amount_in_words, day, money

VIOLET = colors.HexColor('#7C3AED')
MIDNIGHT = colors.HexColor('#0F1026')
GRAY = colors.HexColor('#F4F4F6')
MUTED = colors.HexColor('#6B6B7B')
FONT_DIR = Path(__file__).resolve().parent / 'fonts'
LATIN, LATIN_BOLD, ARABIC, ARABIC_BOLD = 'NotoSans', 'NotoSans-Bold', 'NotoArabic', 'NotoArabic-Bold'


def register_fonts():
    if LATIN in pdfmetrics.getRegisteredFontNames():
        return
    for name, file in ((LATIN, 'NotoSans-Regular'), (LATIN_BOLD, 'NotoSans-Bold'),
                       (ARABIC, 'NotoSansArabic-Regular'), (ARABIC_BOLD, 'NotoSansArabic-Bold')):
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f'{file}.ttf')))
    pdfmetrics.registerFontFamily(LATIN, normal=LATIN, bold=LATIN_BOLD, italic=LATIN, boldItalic=LATIN_BOLD)
    pdfmetrics.registerFontFamily(ARABIC, normal=ARABIC, bold=ARABIC_BOLD, italic=ARABIC, boldItalic=ARABIC_BOLD)


ARABIC_CHARS = '؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿'
HAS_ARABIC = re.compile(f'[{ARABIC_CHARS}]')
ARABIC_RUN = re.compile(f'([{ARABIC_CHARS}]+(?:[\\s،؛؟ـ]+[{ARABIC_CHARS}]+)*)')


def text(value, bold=False):
    """Safe Paragraph markup for one user value (may be mixed Arabic and Latin; newlines kept)."""
    if value in (None, ''):
        return ''
    out = []
    for line in str(value).splitlines() or ['']:
        if HAS_ARABIC.search(line):
            from arabic_reshaper import reshape
            from bidi import get_display
            line = get_display(reshape(line))
            parts = ARABIC_RUN.split(line)
            line = ''.join(f'<font name="{ARABIC_BOLD if bold else ARABIC}">{escape(p)}</font>' if i % 2 else escape(p)
                           for i, p in enumerate(parts))
        else:
            line = escape(line)
        out.append(f'<b>{line}</b>' if bold else line)
    return '<br/>'.join(out)


LABELS = {
    'fr': {'quote': 'DEVIS', 'invoice': 'FACTURE', 'credit_note': 'AVOIR', 'number': 'N°', 'date': 'Date',
           'valid_until': "Valable jusqu'au", 'due_date': "Date d'échéance", 'client': 'Client', 'attn': "À l'attention de",
           'description': 'Désignation', 'qty': 'Qté', 'unit_price': 'Prix unitaire HT', 'amount': 'Montant HT',
           'subtotal': 'Total HT', 'discount': 'Remise', 'taxable': 'Net HT', 'tax': 'TVA', 'total': 'Total TTC',
           'credited': 'Avoirs', 'paid': 'Déjà réglé', 'balance': 'Reste à payer', 'payment': 'Règlement',
           'bank': 'Banque', 'rib': 'RIB', 'ccp': 'CCP', 'invoice_ref': 'Avoir sur la facture', 'reason': 'Motif',
           'words': {'quote': 'Arrêté le présent devis à la somme de', 'invoice': 'Arrêtée la présente facture à la somme de',
                     'credit_note': 'Arrêté le présent avoir à la somme de'},
           'capital': 'Capital social', 'draft': 'BROUILLON', 'void': 'ANNULÉE', 'credited_mark': 'AVOIR ÉMIS',
           'page': 'Page'},
    'en': {'quote': 'QUOTE', 'invoice': 'INVOICE', 'credit_note': 'CREDIT NOTE', 'number': 'No.', 'date': 'Date',
           'valid_until': 'Valid until', 'due_date': 'Due date', 'client': 'Bill to', 'attn': 'Attn',
           'description': 'Description', 'qty': 'Qty', 'unit_price': 'Unit price', 'amount': 'Amount',
           'subtotal': 'Subtotal', 'discount': 'Discount', 'taxable': 'Net', 'tax': 'VAT', 'total': 'Total',
           'credited': 'Credited', 'paid': 'Paid', 'balance': 'Balance due', 'payment': 'Payment details',
           'bank': 'Bank', 'rib': 'RIB', 'ccp': 'CCP', 'invoice_ref': 'Credit note for invoice', 'reason': 'Reason',
           'words': {'quote': 'This quote amounts to', 'invoice': 'This invoice amounts to',
                     'credit_note': 'This credit note amounts to'},
           'capital': 'Share capital', 'draft': 'DRAFT', 'void': 'VOID', 'credited_mark': 'CREDITED', 'page': 'Page'},
    'ar': {'quote': 'عرض سعر', 'invoice': 'فاتورة', 'credit_note': 'فاتورة تخفيض', 'number': 'رقم', 'date': 'التاريخ',
           'valid_until': 'صالح إلى غاية', 'due_date': 'تاريخ الاستحقاق', 'client': 'الزبون', 'attn': 'إلى عناية',
           'description': 'البيان', 'qty': 'الكمية', 'unit_price': 'سعر الوحدة', 'amount': 'المبلغ',
           'subtotal': 'المجموع خارج الرسم', 'discount': 'تخفيض', 'taxable': 'الصافي خارج الرسم',
           'tax': 'ر.ق.م', 'total': 'المجموع بكل الرسوم', 'credited': 'التخفيضات',
           'paid': 'المدفوع', 'balance': 'المتبقي', 'payment': 'طريقة الدفع', 'bank': 'البنك', 'rib': 'RIB',
           'ccp': 'CCP', 'invoice_ref': 'تخفيض على الفاتورة', 'reason': 'السبب',
           'words': {'quote': 'حدد هذا العرض بمبلغ', 'invoice': 'حددت هذه الفاتورة بمبلغ',
                     'credit_note': 'حددت فاتورة التخفيض هذه بمبلغ'},
           'capital': 'رأس المال', 'draft': 'مسودة', 'void': 'ملغاة', 'credited_mark': 'مخفضة', 'page': 'صفحة'},
}


def kind_of(doc):
    from .models import CreditNote, Invoice
    return 'invoice' if isinstance(doc, Invoice) else 'credit_note' if isinstance(doc, CreditNote) else 'quote'


def parties(doc, kind, company):
    """(seller, buyer) dicts: the snapshots frozen at issue when present, otherwise the live records."""
    from .services import buyer_block, seller_block
    invoice = doc if kind == 'invoice' else getattr(doc, 'invoice', None)
    seller = (invoice.seller if invoice is not None and invoice.seller else None) or seller_block(company)
    buyer = (invoice.buyer if invoice is not None and invoice.buyer else None) or buyer_block(doc.account)
    return seller, buyer


def watermark_for(doc, kind, L):
    status = getattr(doc, 'status', '')
    if status == 'DRAFT':
        return L['draft']
    if kind == 'invoice' and status == 'VOID':
        return L['void']
    if kind == 'invoice' and status == 'CREDITED':
        return L['credited_mark']
    return ''


def logo_flowable(company):
    if not company.logo:
        return ''
    try:
        reader = ImageReader(company.logo.path)
        w, h = reader.getSize()
        height = 16 * mm
        width = min(height * w / h, 50 * mm)
        return Image(company.logo.path, width=width, height=width * h / w)
    except Exception:  # a missing or unreadable logo file must not block the document
        return ''


def render_document(doc, kind_label=None):
    from core.models import CompanySettings
    register_fonts()
    company = CompanySettings.load()
    lang = company.document_language if company.document_language in LABELS else 'fr'
    L = LABELS[lang]
    rtl = lang == 'ar'
    kind = kind_of(doc)
    seller, buyer = parties(doc, kind, company)
    lab = lambda key, bold=False: text(L[key], bold)  # noqa: E731

    def kv(label, value, sep=' : '):
        # Lines are laid out left to right, so in Arabic the label goes on the right.
        return f'{value}{sep}{label}' if rtl else f'{label}{sep}{value}'

    align = TA_RIGHT if rtl else TA_LEFT
    base = ParagraphStyle('base', fontName=LATIN, fontSize=9, leading=12, alignment=align)
    small = ParagraphStyle('small', parent=base, fontSize=7.5, leading=10, textColor=MUTED)
    right = ParagraphStyle('right', parent=base, alignment=TA_RIGHT)
    end = ParagraphStyle('end', parent=base, alignment=TA_LEFT if rtl else TA_RIGHT)
    head = ParagraphStyle('head', parent=base, textColor=colors.white, fontName=LATIN_BOLD)
    head_r = ParagraphStyle('head_r', parent=head, alignment=TA_RIGHT)
    P = Paragraph

    buf = io.BytesIO()
    number = doc.number or f'#{doc.pk}'
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=22 * mm, title=f"{L[kind] if not rtl else kind} {number}",
                            author=seller.get('legal_name') or '')
    story = []

    # Header: seller identity | document title.
    seller_lines = [text(seller.get('legal_name'), bold=True)]
    if seller.get('trade_name') and seller.get('trade_name') != seller.get('legal_name'):
        seller_lines.append(text(seller['trade_name']))
    if seller.get('legal_form') or seller.get('capital'):
        form = ' · '.join(x for x in (seller.get('legal_form'), seller.get('capital') and f"{L['capital']} {seller['capital']}") if x)
        seller_lines.append(text(form))
    for key in ('address', 'phone', 'email', 'website'):
        if seller.get(key):
            seller_lines.append(text(seller[key]))
    title = [f'<font size="18" color="#7C3AED">{lab(kind, True)}</font>',
             kv(lab('number'), text(doc.number) if doc.number else text(L['draft']), ' '),
             kv(lab('date'), day(doc.issue_date))]
    if kind == 'quote' and doc.valid_until:
        title.append(kv(lab('valid_until'), day(doc.valid_until)))
    if kind == 'invoice' and doc.due_date:
        title.append(kv(lab('due_date'), day(doc.due_date)))
    if kind == 'credit_note':
        title.append(kv(lab('invoice_ref'), text(doc.invoice.number), ' '))
    left = [logo_flowable(company), P('<br/>'.join(seller_lines), base)]
    left = [x for x in left if x]
    header_cells = [left, P('<br/>'.join(title), end)]
    if rtl:
        header_cells.reverse()
    header = Table([header_cells], colWidths=[100 * mm, 74 * mm])
    header.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
    story += [header, Spacer(1, 3 * mm)]
    ids = [f"{k.upper()} : {text(seller[k])}" for k in ('nif', 'nis', 'rc', 'ai') if seller.get(k)]
    if ids:
        story.append(P(' · '.join(ids), small))
    story.append(Spacer(1, 7 * mm))

    # Buyer block.
    client = [lab('client', True), text(buyer.get('name'), bold=True)]
    for key in ('address', 'email', 'phone'):
        if buyer.get(key):
            client.append(text(buyer[key]))
    buyer_ids = [f"{k.upper()} : {text(buyer[k])}" for k in ('nif', 'nis', 'rc', 'ai') if buyer.get(k)]
    if buyer_ids:
        client.append(' · '.join(buyer_ids))
    if doc.contact_id:
        client.append(kv(lab('attn'), text(str(doc.contact))))
    story += [P('<br/>'.join(client), base), Spacer(1, 6 * mm)]
    if kind == 'credit_note' and doc.reason:
        story += [P(kv(lab('reason', True), text(doc.reason)), base), Spacer(1, 4 * mm)]

    # Lines and totals.
    lines = list(doc.lines.all())
    cols = [P(lab('description'), head), P(lab('qty'), head_r), P(lab('unit_price'), head_r), P(lab('amount'), head_r)]
    rows = [cols]
    for line in lines:
        rows.append([P(text(line.description), base), P(f'{line.quantity.normalize():f}', right),
                     P(money(line.unit_price), right), P(money(line.amount), right)])
    totals = [('subtotal', doc.subtotal)]
    if doc.discount:
        totals += [('discount', -doc.discount), ('taxable', doc.subtotal - doc.discount)]
    tax_label = f"{L['tax']} {doc.tax_rate.normalize():f}%"
    totals += [(tax_label, doc.tax_amount), ('total', doc.total)]
    if kind == 'invoice':
        if doc.amount_credited:
            totals.append(('credited', -doc.amount_credited))
        if doc.amount_paid:
            totals.append(('paid', -doc.amount_paid))
        totals.append(('balance', doc.balance_due))
    n = len(lines)
    for key, value in totals:
        label = text(L[key]) if key in L else text(key)
        rows.append(['', '', P(f'<b>{label}</b>', end), P(f'<b>{money(value)}</b>', right)])
    widths = [92 * mm, 16 * mm, 33 * mm, 33 * mm]
    if rtl:
        rows = [list(reversed(r)) for r in rows]
        widths.reverse()
    label_cols = ((1, 3) if rtl else (0, 2))
    spans = [('SPAN', (label_cols[0], r), (label_cols[1], r)) for r in range(n + 1, len(rows))]
    if not rtl:  # move the label into the first cell of its span (after the RTL reversal it already is)
        for r in rows[n + 1:]:
            r[0], r[2] = r[2], ''
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle(spans + [
        ('BACKGROUND', (0, 0), (-1, 0), MIDNIGHT),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ROWBACKGROUNDS', (0, 1), (-1, n), [colors.white, GRAY]),
        ('LINEABOVE', (0, n + 1), (-1, n + 1), 0.5, MIDNIGHT),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    if not doc.tax_rate and seller.get('tax_exemption_text'):
        story += [Spacer(1, 2 * mm), P(text(seller['tax_exemption_text']), small)]

    story += [Spacer(1, 5 * mm),
              P(kv(text(L['words'][kind]), f'<b>{text(amount_in_words(doc.total, lang))}</b>'), base)]

    if kind == 'invoice' and any(seller.get(k) for k in ('bank_name', 'rib', 'ccp')):
        pay = [lab('payment', True)]
        for key, label in (('bank_name', 'bank'), ('rib', 'rib'), ('ccp', 'ccp')):
            if seller.get(key):
                pay.append(kv(lab(label), text(seller[key])))
        story += [Spacer(1, 5 * mm), P('<br/>'.join(pay), base)]
    if doc.notes:
        story += [Spacer(1, 5 * mm), P(text(doc.notes), base)]

    mark = watermark_for(doc, kind, L)
    footer = seller.get('legal_footer') or ''

    def decorate(canvas, document):
        canvas.saveState()
        if mark:
            canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.12))
            font = ARABIC_BOLD if HAS_ARABIC.search(mark) else LATIN_BOLD
            label = mark
            if font == ARABIC_BOLD:
                from arabic_reshaper import reshape
                from bidi import get_display
                label = get_display(reshape(mark))
            canvas.setFont(font, 80)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, label)
            canvas.restoreState()
            canvas.saveState()
        canvas.setFillColor(MUTED)
        canvas.setFont(LATIN, 7)
        y = 12 * mm
        if footer:
            para = P(text(footer), ParagraphStyle('foot', parent=small, alignment=1))
            _, height = para.wrap(A4[0] - 36 * mm, 20 * mm)
            para.drawOn(canvas, 18 * mm, y)
            y += height
        canvas.drawRightString(A4[0] - 18 * mm, 8 * mm, f"{number} · {document.page}")
        canvas.restoreState()

    pdf.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
