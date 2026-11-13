"""Quote and invoice PDFs (reportlab, no external services)."""

import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VIOLET = colors.HexColor('#7C3AED')
MIDNIGHT = colors.HexColor('#0F1026')
GRAY = colors.HexColor('#F4F4F6')


def da(value):
    q = Decimal(value or 0).quantize(Decimal('0.01'))
    whole, frac = f'{q:.2f}'.split('.')
    sign = '-' if whole.startswith('-') else ''
    whole = whole.lstrip('-')
    groups = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    return f"{sign}{' '.join(groups)},{frac} DA"


def render_document(doc, kind):
    from core.models import CompanySettings
    company = CompanySettings.load()
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f'{kind} {doc.number}', author=company.legal_name)
    styles = getSampleStyleSheet()
    h = styles['Heading1']
    h.textColor = MIDNIGHT
    small = styles['Normal']
    small.fontSize = 9
    story = []

    header = Table([[Paragraph(f'<b>{company.legal_name}</b><br/>{company.address}', small),
                     Paragraph(f'<font size="18" color="#7C3AED"><b>{kind.upper()}</b></font><br/>'
                               f'N° {doc.number}<br/>Date: {doc.issue_date:%d/%m/%Y}', small)]],
                   colWidths=[100 * mm, 74 * mm])
    header.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('ALIGN', (1, 0), (1, 0), 'RIGHT')]))
    story += [header, Spacer(1, 10 * mm)]

    acc = doc.account
    client = [f'<b>{acc.name}</b>']
    for v in (acc.address, acc.city, acc.email, acc.phone):
        if v:
            client.append(str(v))
    if doc.contact_id:
        client.append(f'Attn: {doc.contact}')
    extra = []
    if kind == 'Quote' and getattr(doc, 'valid_until', None):
        extra.append(f'Valid until: {doc.valid_until:%d/%m/%Y}')
    if kind == 'Invoice' and getattr(doc, 'due_date', None):
        extra.append(f'Due date: {doc.due_date:%d/%m/%Y}')
    story += [Paragraph('<br/>'.join(client), small)]
    if extra:
        story += [Spacer(1, 3 * mm), Paragraph('<br/>'.join(extra), small)]
    story.append(Spacer(1, 8 * mm))

    rows = [['Description', 'Qty', 'Unit price', 'Amount']]
    for line in doc.lines.all():
        rows.append([Paragraph(line.description, small), f'{line.quantity.normalize():f}', da(line.unit_price),
                     da(line.amount)])
    rows.append(['', '', 'Subtotal', da(doc.subtotal)])
    if doc.discount:
        rows.append(['', '', 'Discount', da(-doc.discount)])
    if doc.tax_rate:
        rows.append(['', '', f'Tax {doc.tax_rate.normalize():f}%',
                     da((doc.subtotal - doc.discount) * doc.tax_rate / 100)])
    rows.append(['', '', 'Total', da(doc.total)])
    if kind == 'Invoice':
        rows.append(['', '', 'Paid', da(doc.amount_paid)])
        rows.append(['', '', 'Balance due', da(doc.balance_due)])
    t = Table(rows, colWidths=[92 * mm, 16 * mm, 33 * mm, 33 * mm], repeatRows=1)
    n = len(doc.lines.all())
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), MIDNIGHT),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('ROWBACKGROUNDS', (0, 1), (-1, n), [colors.white, GRAY]),
        ('LINEABOVE', (2, n + 1), (-1, n + 1), 0.5, MIDNIGHT),
        ('FONTNAME', (2, n + 1), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    if doc.notes:
        story += [Spacer(1, 8 * mm), Paragraph(doc.notes.replace('\n', '<br/>'), small)]
    pdf.build(story)
    return buf.getvalue()
