import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import Profile

from . import telegram
from .digests import build_digests
from .models import BotState, DigestRun, Notification

log = logging.getLogger('bizloop.scheduler')


def _html_to_text(s):
    return re.sub(r'<[^>]+>', '', s or '')


def flush_outbox(batch=50):
    """Deliver pending notifications to Telegram (retries up to 5 times)."""
    if not telegram.enabled():
        return 0
    sent = 0
    pending = (Notification.objects.filter(send_telegram=True, telegram_sent_at__isnull=True, telegram_attempts__lt=5)
               .select_related('user__profile').order_by('created_at')[:batch])
    for n in pending:
        profile = getattr(n.user, 'profile', None)
        if not profile or not profile.telegram_chat_id or not profile.notify_telegram:
            Notification.objects.filter(pk=n.pk).update(send_telegram=False)
            continue
        if n.kind == Notification.Kind.DIGEST:
            text = n.body
        else:
            text = f'<b>{telegram.escape(n.title)}</b>'
            if n.body:
                text += '\n' + telegram.escape(_html_to_text(n.body))
            if n.link:
                text += f'\n{settings.APP_PUBLIC_URL.rstrip("/")}{n.link}'
        try:
            telegram.send_message(profile.telegram_chat_id, text)
            Notification.objects.filter(pk=n.pk).update(telegram_sent_at=timezone.now(), telegram_error='')
            sent += 1
        except telegram.TelegramError as e:
            Notification.objects.filter(pk=n.pk).update(telegram_attempts=n.telegram_attempts + 1,
                                                        telegram_error=str(e)[:255])
            log.warning('telegram send failed for notification %s: %s', n.pk, e)
    return sent


def poll_telegram():
    """Link Telegram chats to users via `/start <code>` sent to the bot."""
    if not telegram.enabled():
        return 0
    state, _ = BotState.objects.get_or_create(key='update_offset', defaults={'value': '0'})
    try:
        updates = telegram.get_updates(int(state.value or 0))
    except telegram.TelegramError as e:
        log.warning('telegram getUpdates failed: %s', e)
        return 0
    linked = 0
    for u in updates or []:
        state.value = str(u['update_id'] + 1)
        msg = u.get('message') or {}
        text = (msg.get('text') or '').strip()
        chat_id = str((msg.get('chat') or {}).get('id', ''))
        if not chat_id:
            continue
        if text.startswith('/start'):
            code = text.split(maxsplit=1)[1].strip() if ' ' in text else ''
            profile = Profile.objects.filter(telegram_link_code=code).select_related('user').first() if code else None
            try:
                if profile:
                    from core.models import new_link_code
                    profile.telegram_chat_id = chat_id
                    profile.telegram_link_code = new_link_code()  # one-time code
                    profile.save(update_fields=['telegram_chat_id', 'telegram_link_code'])
                    telegram.send_message(chat_id, f'✅ Linked to Bizloop CRM as '
                                                   f'<b>{telegram.escape(profile.user.get_full_name() or profile.user.username)}</b>. '
                                                   f'You will receive your task updates at {", ".join(settings.DIGEST_TIMES)}.')
                    linked += 1
                else:
                    telegram.send_message(chat_id, 'Open Bizloop CRM → Settings → Connect Telegram to link your account.')
            except telegram.TelegramError as e:
                log.warning('telegram reply failed: %s', e)
    state.save(update_fields=['value'])
    return linked


def run_digests_if_due(now=None):
    """Create the 10:00 / 16:00 digests once per slot."""
    now = timezone.localtime(now or timezone.now())
    created = 0
    for i, hhmm in enumerate(settings.DIGEST_TIMES):
        h, m = (int(x) for x in hhmm.split(':'))
        slot_time = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if not (slot_time <= now < slot_time + timedelta(minutes=30)):
            continue
        if now.weekday() in settings.DIGEST_SKIP_WEEKDAYS:
            continue
        slot = f'{now:%Y-%m-%d}T{hhmm}'
        try:
            with transaction.atomic():
                DigestRun.objects.create(slot=slot)
        except IntegrityError:
            continue
        if i > 0:
            ph, pm = (int(x) for x in settings.DIGEST_TIMES[i - 1].split(':'))
            since = now.replace(hour=ph, minute=pm, second=0, microsecond=0)
        else:
            since = (now - timedelta(days=1)).replace(hour=int(settings.DIGEST_TIMES[-1].split(':')[0]), minute=0)
        created += build_digests(hhmm, since)
    return created


def send_reminders(now=None):
    """Follow-up reminders for activities whose due time has arrived."""
    from crmapp.models import Activity
    from notifications.service import notify
    now = now or timezone.now()
    due = Activity.objects.filter(due_at__lte=now, is_done=False, reminder_sent=False).select_related(
        'createdBy', 'contact', 'account')[:200]
    count = 0
    for a in due:
        if a.createdBy:
            who = a.contact or a.account
            notify(a.createdBy, f'Follow-up due: {a.title or a.get_type_display()}',
                   f'{who}' if who else (a.description or '')[:200], Notification.Kind.REMINDER,
                   f'/activities/{a.pk}')
            count += 1
        Activity.objects.filter(pk=a.pk).update(reminder_sent=True)
    return count


def daily_finance(now=None):
    from finance.services import budget_status, run_recurring
    now = timezone.localtime(now or timezone.now())
    slot = f'{now:%Y-%m-%d}T-finance'
    try:
        with transaction.atomic():
            DigestRun.objects.create(slot=slot)
    except IntegrityError:
        return 0
    created = run_recurring(now.date())
    if created:
        from django.contrib.auth import get_user_model
        from core.formatting import money
        from core.roles import FINANCE_ROLES
        from notifications.service import notify
        body = '\n'.join(f'{p.recurring.name}: {money(p.amount)} ({p.due_date:%d/%m/%Y})' for p in created)
        for u in get_user_model().objects.filter(is_active=True, profile__role__in=FINANCE_ROLES):
            notify(u, 'Recurring expenses to confirm', body, Notification.Kind.FINANCE, '/finance/recurring')
    alerts = budget_status(only_alerts=True)
    if alerts:
        from django.contrib.auth import get_user_model
        from notifications.service import notify
        from core.roles import FINANCE_ROLES
        body = '\n'.join(f'{a["category"]}: {a["spent"]} / {a["limit"]} DA ({a["percent"]}%)' for a in alerts)
        for u in get_user_model().objects.filter(is_active=True, profile__role__in=FINANCE_ROLES):
            notify(u, 'Budget alert', body, Notification.Kind.FINANCE, '/finance')
    return len(created)


def tick():
    results = {}
    for name, fn in (('recurring', daily_finance), ('digests', run_digests_if_due), ('reminders', send_reminders),
                     ('telegram_link', poll_telegram), ('telegram_send', flush_outbox)):
        try:
            results[name] = fn()
        except Exception:  # keep the scheduler alive; errors are logged
            log.exception('scheduler job %s failed', name)
    return results
