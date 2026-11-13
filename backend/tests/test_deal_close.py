"""Deal close rules behind the Won / Lost / Reopen buttons."""
from core.models import Role
from crmapp.models import Account
from delivery.models import Project
from sales.models import Deal

from .base import BizloopTestCase


class DealCloseTests(BizloopTestCase):
    def deal(self):
        self.as_(Role.SALES)
        r = self.client.post('/api/deals/', {'title': 'Site', 'account': Account.objects.create(name='C').pk,
                                             'value': '1000.00', 'branch': 'ENGINEERING'})
        self.assertEqual(r.status_code, 201, r.data)
        return r.data['id']

    def test_lost_needs_reason_and_can_be_reopened(self):
        d = self.deal()
        self.assertEqual(self.client.post(f'/api/deals/{d}/move/', {'stage': 'LOST'}).status_code, 400)
        self.assertEqual(self.client.post(f'/api/deals/{d}/move/', {'stage': 'LOST', 'lost_reason': 'Price'}).status_code, 200)
        r = self.client.post(f'/api/deals/{d}/move/', {'stage': 'CONTACTED'})
        self.assertEqual((r.status_code, Deal.objects.get(pk=d).stage), (200, 'CONTACTED'))

    def test_won_deal_cannot_be_reopened_and_keeps_one_project(self):
        d = self.deal()
        self.assertEqual(self.client.post(f'/api/deals/{d}/move/', {'stage': 'WON'}).status_code, 200)
        r = self.client.post(f'/api/deals/{d}/move/', {'stage': 'NEGOTIATION'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Deal.objects.get(pk=d).stage, 'WON')
        self.assertEqual(Project.objects.filter(deal_id=d).count(), 1)
