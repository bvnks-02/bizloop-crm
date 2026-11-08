import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from notifications.jobs import tick

log = logging.getLogger('bizloop.scheduler')


class Command(BaseCommand):
    help = 'Run background jobs: digests, reminders, recurring expenses, Telegram delivery.'

    def add_arguments(self, parser):
        parser.add_argument('--interval', type=int, default=30)
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **opts):
        stop = {'flag': False}

        def _stop(*_):
            stop['flag'] = True

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        log.info('scheduler started (interval %ss)', opts['interval'])
        while not stop['flag']:
            close_old_connections()
            results = tick()
            if any(results.values()):
                log.info('scheduler tick %s', results)
            if opts['once']:
                break
            for _ in range(opts['interval']):
                if stop['flag']:
                    break
                time.sleep(1)
