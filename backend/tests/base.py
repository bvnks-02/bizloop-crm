from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APITestCase

from core.models import Branch, Profile, Role

User = get_user_model()


class BizloopTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('bootstrap', verbosity=0)
        cls.users = {}
        for role, branch in [(Role.CEO, Branch.GENERAL), (Role.COO, Branch.GENERAL), (Role.HR, Branch.GENERAL),
                             (Role.CTO, Branch.ENGINEERING), (Role.CMO, Branch.MEDIA), (Role.HEAD_AI, Branch.AI),
                             (Role.SALES, Branch.GENERAL), (Role.CONTRIBUTOR, Branch.ENGINEERING)]:
            u = User.objects.create_user(username=role.lower(), password='x', first_name=role.title())
            Profile.objects.filter(user=u).update(role=role, branch=branch)
            cls.users[role] = User.objects.get(pk=u.pk)
        cls.contrib2 = User.objects.create_user(username='contrib2', password='x', first_name='Other')

    def setUp(self):
        super().setUp()
        from config import registry
        registry.reset()  # the test database rolls back after each test; the worker cache must too

    def as_(self, role):
        user = self.users[role] if isinstance(role, str) else role
        self.client.force_authenticate(user)
        return user

    def D(self, v):
        return Decimal(str(v))
