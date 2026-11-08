"""Local voice pipeline: speech → text (whisper.cpp server) → structured draft (llama.cpp server).

Nothing here saves data. The result is a draft the user reviews and confirms (constitution V).
"""

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.utils import timezone

log = logging.getLogger(__name__)

INTENTS = ['expense', 'income', 'lead', 'activity', 'task', 'task_update', 'unknown']


class VoiceError(Exception):
    pass


# ------------------------------------------------------------------ speech to text

def to_wav(raw_path):
    """Convert any browser recording (webm/ogg/mp4) to 16 kHz mono WAV with ffmpeg."""
    if not shutil.which('ffmpeg'):
        raise VoiceError('ffmpeg is not installed on the server')
    out = raw_path + '.wav'
    proc = subprocess.run(['ffmpeg', '-nostdin', '-y', '-loglevel', 'error', '-i', raw_path, '-t', '120',
                           '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', out],
                          capture_output=True, timeout=60)
    if proc.returncode != 0:
        raise VoiceError('Could not read the recording')
    return out


def transcribe(uploaded_file):
    if not settings.VOICE_STT_URL:
        raise VoiceError('Speech recognition is not configured (VOICE_STT_URL).')
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, 'input')
        with open(raw, 'wb') as fh:
            for chunk in uploaded_file.chunks():
                fh.write(chunk)
        wav = to_wav(raw)
        with open(wav, 'rb') as fh:
            try:
                r = requests.post(settings.VOICE_STT_URL.rstrip('/') + '/inference',
                                  files={'file': ('audio.wav', fh, 'audio/wav')},
                                  data={'response_format': 'json', 'language': 'en', 'temperature': '0.0'},
                                  timeout=settings.VOICE_TIMEOUT_SECONDS)
                r.raise_for_status()
            except requests.RequestException as e:
                raise VoiceError(f'Speech service unavailable: {e}') from e
    text = (r.json().get('text') or '').strip()
    text = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', text).strip()  # drop [BLANK_AUDIO], (music) etc.
    if not text:
        raise VoiceError('No speech detected. Try again closer to the microphone.')
    return text


# ------------------------------------------------------------------ text to draft

SCHEMA = {
    'type': 'object',
    'properties': {
        'intent': {'type': 'string', 'enum': INTENTS},
        'amount': {'type': ['number', 'null']},
        'category': {'type': ['string', 'null']},
        'account': {'type': ['string', 'null'], 'description': 'money account, e.g. cash, bank, CCP'},
        'description': {'type': ['string', 'null']},
        'date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD'},
        'name': {'type': ['string', 'null'], 'description': 'person name for leads'},
        'company': {'type': ['string', 'null']},
        'phone': {'type': ['string', 'null']},
        'source': {'type': ['string', 'null']},
        'service': {'type': ['string', 'null']},
        'contact': {'type': ['string', 'null']},
        'activity_type': {'type': ['string', 'null'], 'enum': ['CALL', 'EMAIL', 'MEETING', 'NOTE', 'WHATSAPP',
                                                               'FOLLOW_UP', None]},
        'title': {'type': ['string', 'null']},
        'assignee': {'type': ['string', 'null']},
        'priority': {'type': ['string', 'null'], 'enum': ['URGENT', 'HIGH', 'NORMAL', None]},
        'status': {'type': ['string', 'null'], 'enum': ['TODO', 'IN_PROGRESS', 'REVIEW', 'BLOCKED', 'DONE', None]},
        'progress': {'type': ['integer', 'null']},
        'blocker': {'type': ['string', 'null']},
        'project': {'type': ['string', 'null']},
        'due': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD or YYYY-MM-DDTHH:MM'},
    },
    'required': ['intent'],
}

SYSTEM_PROMPT = """You turn short spoken notes from an Algerian agency's CRM users into JSON.
Currency is Algerian dinar (DA). "k" means thousand (3k = 3000). Today is {today}.
Upcoming dates: {calendar}.
Intents:
- expense: money paid out (amount, category, account, description, date, project)
- income: money received that is not an invoice payment
- lead: a new potential client (name, company, phone, source like instagram/tiktok/whatsapp/facebook/referral, service, description)
- activity: a call, meeting, email, WhatsApp or note with a contact (activity_type, contact, title, description, due for follow-ups)
- task: a new task (title, assignee, priority, due, project)
- task_update: progress on an existing task (title, status, progress, blocker)
- unknown: anything that is not one of the above (do not guess)
Known expense categories: {categories}. Known money accounts: {accounts}.
Only use information that was said. Use null for anything not mentioned. Reply with JSON only."""


def _context():
    from finance.models import Category, MoneyAccount
    cats = list(Category.objects.filter(is_active=True, kind='EXPENSE').values_list('name', flat=True)[:40])
    accs = list(MoneyAccount.objects.filter(is_active=True).values_list('name', flat=True)[:20])
    return cats, accs


def extract_llm(text):
    cats, accs = _context()
    today = timezone.localdate()
    calendar = ', '.join(f'{(today + timedelta(days=i)):%A} = {(today + timedelta(days=i)).isoformat()}' for i in range(1, 8))
    prompt = SYSTEM_PROMPT.format(today=f'{today:%A} {today.isoformat()}', calendar=calendar,
                                  categories=', '.join(cats) or 'none', accounts=', '.join(accs) or 'none')
    body = {
        'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': text}],
        'temperature': 0,
        'max_tokens': 300,
        'response_format': {'type': 'json_object', 'schema': SCHEMA},
    }
    try:
        r = requests.post(settings.VOICE_LLM_URL.rstrip('/') + '/v1/chat/completions', json=body,
                          timeout=settings.VOICE_TIMEOUT_SECONDS)
        r.raise_for_status()
        content = r.json()['choices'][0]['message']['content']
        data = json.loads(content)
    except (requests.RequestException, KeyError, ValueError) as e:
        raise VoiceError(f'Language model unavailable: {e}') from e
    if data.get('intent') not in INTENTS:
        data['intent'] = 'unknown'
    return data


WORD_NUM = {'thousand': 1000, 'k': 1000, 'million': 1_000_000, 'hundred': 100}


def parse_amount(text):
    t = text.lower().replace(',', '')
    m = re.search(r'(\d+(?:\.\d+)?)\s*(k|thousand|million|hundred)?\b', t)
    if not m:
        return None
    try:
        n = Decimal(m.group(1))
    except InvalidOperation:
        return None
    if m.group(2):
        n *= WORD_NUM[m.group(2)]
    return float(n)


def extract_rules(text):
    """Deterministic fallback when no language model is running."""
    t = text.lower()
    data = {'intent': 'unknown', 'description': text}
    if re.search(r'\b(paid|spent|bought|expense|cost|payed)\b', t):
        data.update(intent='expense', amount=parse_amount(t))
        for acc in ('cash', 'bank', 'ccp', 'baridimob', 'wallet'):
            if acc in t:
                data['account'] = acc
        m = re.search(r'\bfor (?:the )?([a-z ]+?)(?: from| with| using|$|\.)', t)
        if m:
            data['category'] = m.group(1).strip()
    elif re.search(r'\b(received|got paid|income|earned)\b', t):
        data.update(intent='income', amount=parse_amount(t))
    elif re.search(r'\b(new lead|lead from|potential client|prospect|wants a|interested in)\b', t):
        data['intent'] = 'lead'
        for src in ('instagram', 'tiktok', 'whatsapp', 'facebook', 'linkedin', 'referral'):
            if src in t:
                data['source'] = src
        m = re.search(r'(\+?\d[\d ]{7,}\d)', text)
        if m:
            data['phone'] = m.group(1).replace(' ', '')
    elif re.search(r'\b(called|call with|met|meeting|emailed|whatsapp(?:ed)?|follow up|follow-up)\b', t):
        data['intent'] = 'activity'
        if 'meet' in t:
            data['activity_type'] = 'MEETING'
        elif 'email' in t:
            data['activity_type'] = 'EMAIL'
        elif 'whatsapp' in t:
            data['activity_type'] = 'WHATSAPP'
        elif 'follow' in t:
            data['activity_type'] = 'FOLLOW_UP'
        else:
            data['activity_type'] = 'CALL'
        m = re.search(r'\b(?i:called|call with|met with|met|emailed|whatsapped)\s+([A-Z][\w]+(?: [A-Z][\w]+)?)', text)
        if m:
            data['contact'] = m.group(1)
    elif re.search(r'\b(finished|done with|completed|blocked|stuck|percent|%)\b', t):
        data['intent'] = 'task_update'
        if 'block' in t or 'stuck' in t:
            data['status'] = 'BLOCKED'
            data['blocker'] = text
        elif re.search(r'finished|done with|completed', t):
            data['status'] = 'DONE'
        m = re.search(r'(\d{1,3})\s*(?:%|percent)', t)
        if m:
            data['progress'] = min(int(m.group(1)), 100)
            data['status'] = data.get('status') or 'IN_PROGRESS'
    elif re.search(r'\b(task|todo|to do|remind me to|need to)\b', t):
        data['intent'] = 'task'
        data['title'] = re.sub(r'^(?:new task|task|remind me to|i need to|need to)[:, ]*', '', text, flags=re.I).strip()
        if 'urgent' in t:
            data['priority'] = 'URGENT'
        elif 'important' in t or 'high priority' in t:
            data['priority'] = 'HIGH'
    if 'tomorrow' in t:
        data['due'] = (timezone.localdate() + timedelta(days=1)).isoformat()
    return data


WEEKDAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']


def relative_date(text):
    """Resolve 'today', 'tomorrow', 'next week' and weekday names in code; small models get these wrong."""
    t = text.lower()
    today = timezone.localdate()
    if 'yesterday' in t:
        return today - timedelta(days=1)
    if 'day after tomorrow' in t:
        return today + timedelta(days=2)
    if 'tomorrow' in t:
        return today + timedelta(days=1)
    if re.search(r'\btoday\b|\btonight\b', t):
        return today
    if 'next week' in t:
        return today + timedelta(days=7)
    for i, name in enumerate(WEEKDAYS):
        if re.search(rf'\b{name}\b', t):
            return today + timedelta(days=(i - today.weekday() - 1) % 7 + 1)
    return None


DATE_WORDS = re.compile(r'\d{1,2}[/.-]\d{1,2}|\d{4}-\d{2}-\d{2}|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b', re.I)


def _apply_relative_dates(text, data):
    d = relative_date(text)
    if not d:
        # Money is recorded when it happened: today, unless the user actually said a date.
        if data.get('intent') in ('expense', 'income') and not DATE_WORDS.search(text):
            data['date'] = timezone.localdate().isoformat()
        return data
    key = 'due' if data.get('intent') in ('task', 'activity', 'lead') else 'date'
    current = data.get(key) or ''
    time_part = current[10:] if len(current) > 10 else ''
    m = re.search(r'\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b', text.lower()) if not time_part else None
    if m and ('at ' in text.lower() or m.group(3)):
        h = int(m.group(1)) % 24
        if m.group(3) == 'pm' and h < 12:
            h += 12
        time_part = f'T{h:02d}:{int(m.group(2) or 0):02d}'
    data[key] = d.isoformat() + time_part
    return data


def extract(text):
    if settings.VOICE_LLM_URL:
        try:
            return _apply_relative_dates(text, extract_llm(text)), 'llm'
        except VoiceError as e:
            log.warning('LLM extraction failed, using rules: %s', e)
    return _apply_relative_dates(text, extract_rules(text)), 'rules'
