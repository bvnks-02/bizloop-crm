from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from notifications.digests import build_digests
from notifications.jobs import flush_outbox


class Command(BaseCommand):
    help = 'Build and send a task digest now (e.g. to test Telegram, or resend a missed slot).'

    def add_arguments(self, parser):
        parser.add_argument('--label', default=timezone.localtime().strftime('%H:%M'))
        parser.add_argument('--hours', type=int, default=6, help='Include tasks completed in the last N hours')

    def handle(self, *args, **opts):
        n = build_digests(opts['label'], timezone.now() - timedelta(hours=opts['hours']))
        sent = flush_outbox(batch=500)
        self.stdout.write(self.style.SUCCESS(f'{n} digests created, {sent} sent to Telegram'))
