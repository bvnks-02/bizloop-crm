"""Reset path when nobody can sign in (e.g. the only CEO forgot the password) (audit B2-04).

    docker compose -f docker-compose.prod.yml exec api python manage.py reset_login <username>

Prints a one-time password once, ends every session of that person, clears a lockout and forces a new password
at the next sign-in. Team members other than the CEO are reset from Team in the app.
"""
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core.audit import record
from core.authentication import end_sessions
from core.models import AuditLog, Profile


class Command(BaseCommand):
    help = 'Give a user a one-time password that must be changed at next sign-in.'

    def add_arguments(self, parser):
        parser.add_argument('username')

    def handle(self, username, **options):
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise CommandError(f'No user "{username}".')
        password = secrets.token_urlsafe(12)
        user.set_password(password)
        user.is_active = True
        user.save(update_fields=['password', 'is_active'])
        end_sessions(user)
        Profile.objects.filter(user=user).update(must_change_password=True)
        AuditLog.objects.filter(action=AuditLog.Action.LOGIN, model='auth.login',
                                object_repr=username.lower(), changes__result='failed').update(
            changes={'result': 'failed-cleared'})
        record(None, AuditLog.Action.UPDATE, user, {'password': 'reset from the server shell', 'sessions': 'ended'})
        self.stdout.write(f'One-time password for {username}: {password}')
        self.stdout.write('It must be changed at the next sign-in. It is not stored anywhere else.')
