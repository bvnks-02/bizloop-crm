"""Idempotent first-run setup: default lists and the first CEO account."""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Branch, Profile, Role

EXPENSE_CATEGORIES = [
    ('Ads & UGC campaigns', True), ('Tools & subscriptions', False), ('Hosting & infrastructure', False),
    ('Equipment', False), ('Contributor payouts', False), ('Rent & office', False), ('Taxes & fees', False),
    ('Transport', False), ('Food & hospitality', False), ('Training', False), ('Other expenses', False),
]
INCOME_CATEGORIES = ['Client payments', 'Other income']
SERVICES = [
    ('Landing page', Branch.ENGINEERING, '20000.00', 'page'),
    ('Business website', Branch.ENGINEERING, '80000.00', 'project'),
    ('Custom web application', Branch.ENGINEERING, '250000.00', 'project'),
    ('Mobile app', Branch.ENGINEERING, '300000.00', 'project'),
    ('Brand identity', Branch.MEDIA, '45000.00', 'project'),
    ('Social media content pack', Branch.MEDIA, '30000.00', 'month'),
    ('UGC video', Branch.MEDIA, '8000.00', 'video'),
    ('AI agent — discovery & prototype', Branch.AI, '150000.00', 'project'),
    ('AI agent subscription', Branch.AI, '25000.00', 'month'),
]
CONTACT_SOURCES = ['Instagram', 'TikTok', 'WhatsApp', 'Facebook', 'LinkedIn', 'Landing page', 'Referral', 'Event']
CONTACT_STATUSES = ['New', 'Active client', 'Past client', 'Partner', 'Supplier']
ACTIVITY_STATUSES = ['Planned', 'Completed', 'No answer', 'Rescheduled']


class Command(BaseCommand):
    help = 'Create default categories, services, lookups and (optionally) the first CEO user.'

    @transaction.atomic
    def handle(self, *args, **opts):
        from crmapp.models import ActivityStatus, ContactSource, ContactStatus
        from finance.models import Category, MoneyAccount
        from sales.models import Service

        for name, acq in EXPENSE_CATEGORIES:
            Category.objects.get_or_create(name=name, kind=Category.Kind.EXPENSE, defaults={'is_acquisition': acq})
        for name in INCOME_CATEGORIES:
            Category.objects.get_or_create(name=name, kind=Category.Kind.INCOME)
        if not MoneyAccount.objects.exists():
            MoneyAccount.objects.create(name='Cash box', kind=MoneyAccount.Kind.CASH)
            MoneyAccount.objects.create(name='Bank account', kind=MoneyAccount.Kind.BANK)
            MoneyAccount.objects.create(name='CCP / BaridiMob', kind=MoneyAccount.Kind.CCP)
        if not Service.objects.exists():
            for name, branch, price, unit in SERVICES:
                Service.objects.create(name=name, branch=branch, unit_price=price, unit=unit)
        for model, values in ((ContactSource, CONTACT_SOURCES), (ContactStatus, CONTACT_STATUSES),
                              (ActivityStatus, ACTIVITY_STATUSES)):
            if not model.objects.exists():
                model.objects.bulk_create([model(status=v) for v in values])

        User = get_user_model()
        username = os.environ.get('BIZLOOP_CEO_USERNAME')
        password = os.environ.get('BIZLOOP_CEO_PASSWORD')
        if username and password and not User.objects.filter(username=username).exists():
            user = User.objects.create_superuser(username=username, password=password,
                                                 email=os.environ.get('BIZLOOP_CEO_EMAIL', ''),
                                                 first_name=os.environ.get('BIZLOOP_CEO_FIRST_NAME', ''))
            # The password sits in .env: force a new one at first sign-in (audit B1-10).
            Profile.objects.filter(user=user).update(role=Role.CEO, must_change_password=True)
            self.stdout.write(self.style.SUCCESS(f'Created CEO user "{username}"'))
        # Legacy activities only had a contact; link them to that contact's account too.
        from django.db.models import OuterRef, Subquery
        from crmapp.models import Activity, Contact
        Activity.objects.filter(account__isnull=True, contact__account__isnull=False).update(
            account=Subquery(Contact.objects.filter(pk=OuterRef('contact_id')).values('account_id')[:1]))
        for user in User.objects.filter(profile__isnull=True):
            Profile.objects.create(user=user, role=Role.CEO if user.is_superuser else Role.CONTRIBUTOR)
        self.stdout.write(self.style.SUCCESS('Bootstrap complete'))
