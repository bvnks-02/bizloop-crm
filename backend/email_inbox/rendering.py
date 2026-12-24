"""Bizloop email templates: plain text in, email-safe HTML out (tables, inline styles, readable without images).

letter    everyday messages and replies: the text, then a branded signature. It should look like a person wrote it.
document  summaries, quotes and updates: logo, title, optional facts table and one button.
Every email keeps its plain-text version; the HTML only dresses it."""
import re
from html import escape

from django.conf import settings

FONT = 'font-family:Inter,Arial,Helvetica,sans-serif'
SIGNATURE_MARK = '\n\n-- \n'  # the delimiter with_signature() writes
BULLET = re.compile(r'^\s*[-•] ')


def _paragraphs(text):
    out = []
    for block in re.split(r'\n\s*\n', text.strip()):
        lines = block.split('\n')
        if all(BULLET.match(line) for line in lines):
            items = ''.join(f'<li style="margin:0 0 6px">{escape(BULLET.sub("", line))}</li>' for line in lines)
            out.append(f'<ul style="margin:0 0 16px;padding-left:20px">{items}</ul>')
        else:
            out.append(f'<p style="margin:0 0 16px">{"<br>".join(escape(line) for line in lines)}</p>')
    return ''.join(out)


def _signature(text):
    lines = [line.strip() for line in text.strip().split('\n') if line.strip()]
    if not lines:
        return ''
    rest = ''.join(f'<br><span style="color:#6B6B7E">{escape(line)}</span>' for line in lines[1:])
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0" style="{FONT};font-size:13px;line-height:1.5;color:#1F2028;margin-top:8px"><tr>'
        f'<td style="padding-right:14px;vertical-align:top"><img src="{settings.MAIL_PUBLIC_URL}/email/icon.png" width="44" height="44" alt="Bizloop AI" style="display:block;border:0;border-radius:12px"></td>'
        f'<td style="border-left:2px solid #7C3AED;padding-left:14px"><strong style="font-size:15px">{escape(lines[0])}</strong>{rest}</td></tr></table>')


def _page(inner, background):
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="light"></head><body style="margin:0;padding:0;background:{background}">{inner}</body></html>')


def _opt_out(url):
    if not url:
        return ''
    return (f'<p style="{FONT};font-size:12px;color:#6B6B7E;margin:20px 0 0">'
            f'<a href="{escape(url)}" style="color:#6B6B7E">Ne plus recevoir ces e-mails / Unsubscribe</a></p>')


def render(body, *, kind='LETTER', title='', facts=(), opt_out_url=''):
    text, _, signature = body.partition(SIGNATURE_MARK)
    sign = _signature(signature)
    if kind != 'DOCUMENT':
        return _page(f'<div style="{FONT};font-size:15px;line-height:1.6;color:#1F2028;padding:24px;max-width:600px">'
                     f'{_paragraphs(text)}{sign}{_opt_out(opt_out_url)}</div>', '#FFFFFF')
    cell = 'padding:11px 0;border-top:1px solid #D9D9E0'
    rows = ''.join(f'<tr><td style="{cell};color:#6B6B7E">{escape(str(k))}</td><td align="right" style="{cell};font-weight:600">{escape(str(v))}</td></tr>'
                   for k, v in facts)
    table = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="{FONT};font-size:15px;color:#1F2028;margin:4px 0 24px">{rows}</table>' if rows else ''
    return _page(
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F4F6"><tr><td align="center" style="padding:28px 12px">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#FFFFFF;border-radius:12px;overflow:hidden">'
        '<tr><td style="height:4px;font-size:0;line-height:0;background:#7C3AED;background-image:linear-gradient(135deg,#7C3AED,#F59E0B)">&nbsp;</td></tr>'
        f'<tr><td style="padding:28px 32px 0"><img src="{settings.MAIL_PUBLIC_URL}/email/lockup.png" width="150" alt="Bizloop AI" style="display:block;border:0"></td></tr>'
        f'<tr><td style="{FONT};font-size:15px;line-height:1.6;color:#1F2028;padding:28px 32px 32px">'
        f'<h1 style="font-family:\'Space Grotesk\',Arial,Helvetica,sans-serif;font-size:26px;line-height:1.2;margin:0 0 18px;color:#0F1026">{escape(title)}</h1>'
        f'{_paragraphs(text)}{table}{sign}{_opt_out(opt_out_url)}</td></tr></table>'
        f'<p style="{FONT};font-size:12px;color:#6B6B7E;margin:18px 0 0">Bizloop AI &middot; <a href="https://bizloop.consulting" style="color:#6B6B7E">bizloop.consulting</a></p>'
        '</td></tr></table>', '#F4F4F6')
