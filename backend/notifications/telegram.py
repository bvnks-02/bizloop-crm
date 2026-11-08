"""Minimal Telegram Bot API client (no extra dependencies)."""

import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)

MAX_LEN = 4000


class TelegramError(Exception):
    pass


def enabled():
    return bool(settings.TELEGRAM_BOT_TOKEN)


def call(method, **params):
    if not enabled():
        raise TelegramError('Telegram bot token is not configured')
    try:
        base = settings.TELEGRAM_API_BASE.rstrip('/')
        r = requests.post(f'{base}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}', json=params, timeout=15)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise TelegramError(str(e)) from e
    if not data.get('ok'):
        raise TelegramError(data.get('description', 'unknown error'))
    return data.get('result')


def escape(text):
    return (text or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def send_message(chat_id, text):
    chunks = [text[i:i + MAX_LEN] for i in range(0, len(text), MAX_LEN)] or ['']
    for chunk in chunks:
        call('sendMessage', chat_id=chat_id, text=chunk, parse_mode='HTML', disable_web_page_preview=True)


def get_updates(offset):
    return call('getUpdates', offset=offset, timeout=0, allowed_updates=['message'])
