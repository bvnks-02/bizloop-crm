"""Phase 0.7: field-visibility matrix (audit B2-03, B3-03, B3-04, B6-01, V1-26, B8-01).

For each role and each list endpoint, the exact sensitive keys a role may see are asserted.
"""
from core.models import Role
from crmapp.models import Account, Activity, Contact
from delivery.models import Project
from sales.models import Deal, Lead

from .base import BizloopTestCase

ALL_ROLES = [Role.CEO, Role.COO, Role.HR, Role.CTO, Role.CMO, Role.HEAD_AI, Role.SALES, Role.CONTRIBUTOR]
SALES_READ = {Role.CEO, Role.HR, Role.SALES, Role.COO, Role.CTO, Role.CMO, Role.HEAD_AI}

DIRECTORY_KEYS = {'id', 'username', 'name', 'first_name', 'last_name', 'is_active', 'profile'}
DIRECTORY_PROFILE_KEYS = {'role', 'branch', 'job_title', 'skills', 'telegram_linked'}
PRIVATE_USER_KEYS = {'email', 'last_login', 'date_joined'}
PRIVATE_PROFILE_KEYS = {'phone', 'employee_id', 'default_commission_rate'}


def rows(resp):
    data = resp.data
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class FieldVisibilityTests(BizloopTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        c = cls.users[Role.CONTRIBUTOR]
        cls.account = Account.objects.create(name='Client')
        cls.deal = Deal.objects.create(title='Big deal', account=cls.account, owner=cls.users[Role.SALES],
                                       value=80000, branch='MEDIA')
        cls.lead = Lead.objects.create(name='Lead', phone='0550', owner=cls.users[Role.SALES], branch='MEDIA')
        cls.project = Project.objects.create(name='Site', account=cls.account, owner=cls.users[Role.COO],
                                             budget=80000, deal=cls.deal, postmortem='internal lessons',
                                             branch='ENGINEERING')
        cls.project.members.add(c)
        cls.contact = Contact.objects.create(first_name='Amine', account=cls.account)
        cls.note_deal = Activity.objects.create(title='Negotiation', description='client can pay 90k',
                                                account=cls.account, deal=cls.deal)
        cls.note_lead = Activity.objects.create(title='Lead call', description='lead notes', lead=cls.lead)
        cls.note_plain = Activity.objects.create(title='Kickoff', description='kickoff call', account=cls.account)

    def test_team_directory(self):
        for role in ALL_ROLES:
            self.as_(role)
            r = self.client.get('/api/users/')
            self.assertEqual(r.status_code, 200, role)
            row = next(u for u in rows(r) if u['id'] == self.users[Role.CEO].pk)
            if role in (Role.CEO, Role.HR):
                self.assertTrue(PRIVATE_USER_KEYS <= set(row), role)
                self.assertIn('phone', row['profile'])
                self.assertEqual('default_commission_rate' in row['profile'], role in (Role.CEO, Role.HR), role)
            else:
                self.assertEqual(set(row), DIRECTORY_KEYS, role)
                self.assertEqual(set(row['profile']), DIRECTORY_PROFILE_KEYS, role)
            detail = self.client.get(f'/api/users/{self.users[Role.CEO].pk}/').data
            self.assertEqual(set(detail) & PRIVATE_USER_KEYS == PRIVATE_USER_KEYS, role in (Role.CEO, Role.HR))

    def test_project_money_fields(self):
        for role in ALL_ROLES:
            self.as_(role)
            r = self.client.get('/api/projects/')
            self.assertEqual(r.status_code, 200, role)
            found = [p for p in rows(r) if p['id'] == self.project.pk]
            if not found:
                continue
            p = found[0]
            sees_money = role in SALES_READ
            self.assertEqual('budget' in p, sees_money, role)
            self.assertEqual('deal' in p, sees_money, role)
            self.assertEqual('postmortem' in p, sees_money, role)
        self.as_(Role.CONTRIBUTOR)
        csv = b''.join(self.client.get('/api/projects/export/').streaming_content).decode()
        self.assertNotIn('budget', csv.splitlines()[0])
        self.assertNotIn('80000', csv)

    def test_contributor_cannot_write_budget(self):
        project = Project.objects.create(name='Mine', owner=self.users[Role.CONTRIBUTOR], budget=100)
        self.as_(Role.CONTRIBUTOR)
        self.client.patch(f'/api/projects/{project.pk}/', {'budget': '999999.00'}, format='json')
        project.refresh_from_db()
        self.assertEqual(project.budget, 100)

    def test_account_open_deal_value(self):
        for role in ALL_ROLES:
            self.as_(role)
            r = self.client.get('/api/accounts/')
            row = next((a for a in rows(r) if a['id'] == self.account.pk), None)
            self.assertIsNotNone(row, role)
            self.assertEqual('open_deals_value' in row, role in SALES_READ, role)

    def visible_notes(self, role):
        self.as_(role)
        return {a['id'] for a in rows(self.client.get('/api/activities/'))}

    def test_activities_follow_their_parent(self):
        self.assertEqual(self.visible_notes(Role.HR), {self.note_plain.pk, self.note_deal.pk, self.note_lead.pk})  # full access
        self.assertEqual(self.visible_notes(Role.CONTRIBUTOR), {self.note_plain.pk})
        self.assertEqual(self.visible_notes(Role.CTO), {self.note_plain.pk})  # deal and lead are in MEDIA
        self.assertEqual(self.visible_notes(Role.CMO), {self.note_plain.pk, self.note_deal.pk, self.note_lead.pk})
        self.assertEqual(self.visible_notes(Role.SALES), {self.note_plain.pk, self.note_deal.pk, self.note_lead.pk})
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(rows(self.client.get(f'/api/activities/?deal={self.deal.pk}')), [])

    def test_activity_cannot_attach_to_records_out_of_scope(self):
        self.as_(Role.CTO)
        r = self.client.post('/api/activities/', {'title': 'x', 'deal': self.deal.pk})
        self.assertEqual(r.status_code, 400)
        other = Account.objects.create(name='Not my client')
        self.as_(Role.CONTRIBUTOR)
        r = self.client.post('/api/activities/', {'title': 'x', 'account': other.pk})
        self.assertIn(r.status_code, (400, 403))

    def test_voice_matching_stays_in_scope(self):
        from voice.resolve import build_draft
        secret = Project.objects.create(name='Secret Rebrand', owner=self.users[Role.CEO])
        draft = build_draft({'intent': 'task', 'title': 'x', 'project': 'Secret Rebrand'},
                            self.users[Role.CONTRIBUTOR])
        self.assertNotIn('project', draft['fields'])
        Contact.objects.create(first_name='Hidden', last_name='Person')
        draft = build_draft({'intent': 'activity', 'title': 'x', 'contact': 'Hidden Person'},
                            self.users[Role.CONTRIBUTOR])
        self.assertNotIn('contact', draft['fields'])
        draft = build_draft({'intent': 'task', 'title': 'x', 'project': 'Secret Rebrand'}, self.users[Role.CEO])
        self.assertEqual(draft['fields']['project'], secret.pk)
