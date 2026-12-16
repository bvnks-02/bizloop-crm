"""Thin wrapper around the Resend API: outbound sends and fetching a received email with its attachments.

Resend is the only provider — no Titan mailbox exists. The `email.received` webhook carries
metadata only, so the body is fetched from GET /emails/receiving/{id} and attachment files from
the short-lived signed URLs of GET /emails/receiving/{id}/attachments.
"""

import base64
from urllib.parse import urlsplit

import requests
from django.conf import settings

RESEND_API_BASE = 'https://api.resend.com'
TIMEOUT = 15
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


def _headers():
    return {'Authorization': f'Bearer {settings.RESEND_API_KEY}', 'Content-Type': 'application/json'}


def send_email(*, from_address, to, subject, text, html=None, cc=None, bcc=None, reply_to=None, headers=None,
               attachments=None):
    """Send via Resend's POST /emails. `attachments` is [(filename, bytes)]. Returns the JSON response (has `id`)."""
    payload = {'from': from_address, 'to': to, 'subject': subject, 'text': text}
    if html:
        payload['html'] = html
    if cc:
        payload['cc'] = cc
    if bcc:
        payload['bcc'] = bcc
    if reply_to:
        payload['reply_to'] = reply_to
    if headers:
        payload['headers'] = headers
    if attachments:
        payload['attachments'] = [{'filename': name, 'content': base64.b64encode(data).decode()}
                                  for name, data in attachments]
    resp = requests.post(f'{RESEND_API_BASE}/emails', json=payload, headers=_headers(), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_inbound_email(email_id):
    """Fetch the full body and headers for a received email by id (the webhook is metadata-only)."""
    resp = requests.get(f'{RESEND_API_BASE}/emails/receiving/{email_id}', headers=_headers(), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def list_inbound_attachments(email_id):
    resp = requests.get(f'{RESEND_API_BASE}/emails/receiving/{email_id}/attachments', headers=_headers(),
                        timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json().get('data', [])


def download_attachment(url):
    """Download one attachment from its signed URL; None when it is not https or larger than the limit."""
    if urlsplit(url).scheme != 'https':
        return None
    with requests.get(url, stream=True, timeout=TIMEOUT * 4) as resp:
        resp.raise_for_status()
        chunks, total = [], 0
        for chunk in resp.iter_content(64 * 1024):
            total += len(chunk)
            if total > MAX_ATTACHMENT_BYTES:
                return None
            chunks.append(chunk)
    return b''.join(chunks)
