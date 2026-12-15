"""Thin wrapper around the Resend API: outbound sends and fetching a received email's body.

Resend is the only provider — no Titan mailbox exists. The `email.received` webhook carries
metadata only, so the body is fetched from GET /emails/receiving/{id}.
"""

import requests
from django.conf import settings

RESEND_API_BASE = 'https://api.resend.com'
TIMEOUT = 15


def _headers():
    return {'Authorization': f'Bearer {settings.RESEND_API_KEY}', 'Content-Type': 'application/json'}


def send_email(*, from_address, to, subject, text, html=None, reply_to=None, headers=None):
    """Send via Resend's POST /emails. Returns the parsed JSON response (has `id`)."""
    payload = {'from': from_address, 'to': to, 'subject': subject, 'text': text}
    if html:
        payload['html'] = html
    if reply_to:
        payload['reply_to'] = reply_to
    if headers:
        payload['headers'] = headers
    resp = requests.post(f'{RESEND_API_BASE}/emails', json=payload, headers=_headers(), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_inbound_email(email_id):
    """Fetch the full body/attachments for a received email by id (metadata-only webhook)."""
    resp = requests.get(f'{RESEND_API_BASE}/emails/receiving/{email_id}', headers=_headers(), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()
