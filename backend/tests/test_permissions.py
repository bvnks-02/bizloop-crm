from core.models import AuditLog, Role
from crmapp.models import Account
from delivery.models import Project, Task
from sales.models import Deal

from .base import BizloopTestCase

FINANCE_URLS = ['/api/finance/accounts/', '/api/finance/transactions/', '/api/finance/commissions/',
                '/api/finance/reports/summary/', '/api/finance/reports/pnl/', '/api/invoices/', '/api/quotes/',
                '/api/payments/']


class AuthTests(BizloopTestCase):
    def test_anonymous_refused_everywhere(self):
        for url in ['/api/accounts/', '/api/contacts/', '/api/deals/', '/api/tasks/', '/api/dashboard/',
                    '/api/search/?q=ab'] + FINANCE_URLS:
            self.assertIn(self.client.get(url).status_code, (401, 403), url)

    def test_login_with_username_or_email(self):
        u = self.users[Role.SALES]
        u.email = 'sales@bizloop.dz'
        u.set_password('Very-Secret-Pass-1')
        u.save()
        r = self.client.post('/api/auth/login/', {'username': 'sales', 'password': 'Very-Secret-Pass-1'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('access', r.data)
        r = self.client.post('/api/auth/login/', {'username': 'sales@bizloop.dz', 'password': 'Very-Secret-Pass-1'})
        self.assertEqual(r.status_code, 200)
        r = self.client.post('/api/auth/login/', {'username': 'sales', 'password': 'wrong'})
        self.assertEqual(r.status_code, 401)

    def test_me_exposes_role_permissions(self):
        self.as_(Role.SALES)
        r = self.client.get('/api/auth/me/')
        self.assertEqual(r.data['role'], 'SALES')
        self.assertTrue(r.data['permissions']['finance'])
        self.as_(Role.CTO)
        r = self.client.get('/api/auth/me/')
        self.assertFalse(r.data['permissions']['finance'])
        self.assertEqual(r.data['permissions']['head_branch'], 'ENGINEERING')

    def test_user_cannot_change_own_role_via_me(self):
        self.as_(Role.CONTRIBUTOR)
        self.client.patch('/api/auth/me/', {'profile': {'role': 'CEO'}}, format='json')
        self.users[Role.CONTRIBUTOR].profile.refresh_from_db()
        self.assertEqual(self.users[Role.CONTRIBUTOR].profile.role, Role.CONTRIBUTOR)


class FinanceAccessTests(BizloopTestCase):
    def test_only_ceo_hr_and_sales_reach_finance(self):
        for role in Role:
            self.as_(role)
            for url in FINANCE_URLS:
                code = self.client.get(url).status_code
                if role in (Role.CEO, Role.HR, Role.SALES):
                    self.assertEqual(code, 200, f'{role} {url}')
                else:
                    self.assertEqual(code, 403, f'{role} {url}')

    def test_dashboard_hides_finance_from_others(self):
        self.as_(Role.COO)
        self.assertNotIn('finance', self.client.get('/api/dashboard/').data)
        self.as_(Role.SALES)
        self.assertIn('finance', self.client.get('/api/dashboard/').data)

    def test_project_economics_finance_only(self):
        p = Project.objects.create(name='P', owner=self.users[Role.COO])
        self.as_(Role.COO)
        self.assertEqual(self.client.get(f'/api/projects/{p.pk}/economics/').status_code, 403)
        self.as_(Role.CEO)
        self.assertEqual(self.client.get(f'/api/projects/{p.pk}/economics/').status_code, 200)


class PeopleTests(BizloopTestCase):
    def test_only_ceo_and_hr_create_users(self):
        payload = {'username': 'newbie', 'first_name': 'New', 'password': 'Strong-Pass-123!',
                   'profile': {'role': 'CONTRIBUTOR', 'branch': 'MEDIA'}}
        self.as_(Role.COO)
        self.assertEqual(self.client.post('/api/users/', payload, format='json').status_code, 403)
        self.as_(Role.HR)
        self.assertEqual(self.client.post('/api/users/', {**payload, 'username': 'hr-made'}, format='json').status_code, 201)
        self.as_(Role.CEO)
        r = self.client.post('/api/users/', payload, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['profile']['branch'], 'MEDIA')

    def test_hr_edits_profile_and_role(self):
        target = self.users[Role.CONTRIBUTOR]
        self.as_(Role.HR)
        r = self.client.patch(f'/api/users/{target.pk}/', {'profile': {'job_title': 'Designer'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.patch(f'/api/users/{target.pk}/', {'profile': {'role': 'SALES'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_other_roles_cannot_change_roles(self):
        target = self.users[Role.CONTRIBUTOR]
        self.as_(Role.COO)
        r = self.client.patch(f'/api/users/{target.pk}/', {'profile': {'role': 'CEO'}}, format='json')
        self.assertIn(r.status_code, (400, 403))

    def test_delete_user_deactivates(self):
        self.as_(Role.CEO)
        target = self.contrib2
        self.assertEqual(self.client.delete(f'/api/users/{target.pk}/').status_code, 204)
        target.refresh_from_db()
        self.assertFalse(target.is_active)

    def test_audit_log_ceo_only(self):
        self.as_(Role.SALES)
        self.assertEqual(self.client.get('/api/audit-log/').status_code, 403)
        self.as_(Role.CEO)
        self.assertEqual(self.client.get('/api/audit-log/').status_code, 200)


class CRMAccessTests(BizloopTestCase):
    def test_contributor_reads_only_project_accounts(self):
        a1 = Account.objects.create(name='Visible')
        Account.objects.create(name='Hidden')
        p = Project.objects.create(name='X', account=a1, owner=self.users[Role.COO])
        p.members.add(self.users[Role.CONTRIBUTOR])
        self.as_(Role.CONTRIBUTOR)
        names = [a['name'] for a in self.client.get('/api/accounts/').data['results']]
        self.assertEqual(names, ['Visible'])
        self.assertEqual(self.client.post('/api/accounts/', {'name': 'Nope'}).status_code, 403)

    def test_only_ceo_deletes_accounts(self):
        a = Account.objects.create(name='Del')
        self.as_(Role.SALES)
        self.assertEqual(self.client.delete(f'/api/accounts/{a.pk}/').status_code, 403)
        self.as_(Role.CEO)
        self.assertEqual(self.client.delete(f'/api/accounts/{a.pk}/').status_code, 204)
        self.assertTrue(AuditLog.objects.filter(model='crmapp.account', action='delete', object_id=str(a.pk)).exists())

    def test_create_records_creator_and_audit(self):
        self.as_(Role.SALES)
        r = self.client.post('/api/accounts/', {'name': 'Apex', 'industry': 'FINANCE'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['createdBy']['id'], self.users[Role.SALES].pk)
        self.assertTrue(AuditLog.objects.filter(model='crmapp.account', action='create').exists())


class SalesScopingTests(BizloopTestCase):
    def test_branch_head_sees_and_writes_only_own_branch(self):
        Deal.objects.create(title='Eng', branch='ENGINEERING', owner=self.users[Role.SALES])
        Deal.objects.create(title='Media', branch='MEDIA', owner=self.users[Role.SALES])
        self.as_(Role.CTO)
        titles = [d['title'] for d in self.client.get('/api/deals/').data['results']]
        self.assertEqual(titles, ['Eng'])
        r = self.client.post('/api/deals/', {'title': 'Other', 'branch': 'MEDIA', 'value': '100'})
        self.assertEqual(r.status_code, 403)
        r = self.client.post('/api/deals/', {'title': 'Mine', 'branch': 'ENGINEERING', 'value': '100'})
        self.assertEqual(r.status_code, 201, r.data)

    def test_contributor_has_no_sales_access(self):
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/leads/').status_code, 403)
        self.assertEqual(self.client.get('/api/deals/').status_code, 403)

    def test_coo_reads_but_cannot_write_deals(self):
        self.as_(Role.COO)
        self.assertEqual(self.client.get('/api/deals/').status_code, 200)
        self.assertEqual(self.client.post('/api/deals/', {'title': 'x', 'value': '1'}).status_code, 403)


class TaskPermissionTests(BizloopTestCase):
    def setUp(self):
        self.project = Project.objects.create(name='Site', owner=self.users[Role.CTO], branch='ENGINEERING')
        self.task = Task.objects.create(title='Build', project=self.project, assignee=self.users[Role.CONTRIBUTOR])

    def test_contributor_sees_only_own_tasks(self):
        Task.objects.create(title='Not mine', assignee=self.contrib2)
        self.as_(Role.CONTRIBUTOR)
        titles = [t['title'] for t in self.client.get('/api/tasks/').data['results']]
        self.assertEqual(titles, ['Build'])

    def test_assignee_updates_progress_but_not_reassign(self):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.patch(f'/api/tasks/{self.task.pk}/', {'progress': 50, 'status': 'IN_PROGRESS'})
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.patch(f'/api/tasks/{self.task.pk}/', {'assignee': self.contrib2.pk})
        self.assertEqual(r.status_code, 403)

    def test_blocked_requires_reason_and_notifies(self):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.patch(f'/api/tasks/{self.task.pk}/', {'status': 'BLOCKED'})
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f'/api/tasks/{self.task.pk}/', {'status': 'BLOCKED', 'blocker': 'Waiting for logo'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.users[Role.COO].notifications.filter(kind='BLOCKED').exists())
        self.assertTrue(self.users[Role.CTO].notifications.filter(kind='BLOCKED').exists())

    def test_hr_manages_tasks(self):
        self.as_(Role.HR)
        self.assertEqual(self.client.get('/api/tasks/').status_code, 200)
        self.assertEqual(self.client.patch(f'/api/tasks/{self.task.pk}/', {'progress': 10}).status_code, 200)
        r = self.client.post('/api/tasks/', {'title': 'For someone', 'assignee': self.contrib2.pk})
        self.assertEqual(r.status_code, 201, r.data)

    def test_contributor_creates_only_personal_tasks(self):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.post('/api/tasks/', {'title': 'Self'})
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/tasks/', {'title': 'For other', 'assignee': self.contrib2.pk})
        self.assertEqual(r.status_code, 403)

    def test_branch_head_assigns_and_assignee_is_notified(self):
        self.as_(Role.CTO)
        r = self.client.post('/api/tasks/', {'title': 'Deploy', 'project': self.project.pk,
                                             'assignee': self.users[Role.CONTRIBUTOR].pk, 'priority': 'URGENT'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(self.users[Role.CONTRIBUTOR].notifications.filter(kind='ASSIGNED').exists())


class HRFullAccessTests(BizloopTestCase):
    """HR has every permission the CEO has."""

    def test_hr_permissions_match_ceo(self):
        self.as_(Role.CEO)
        ceo = self.client.get('/api/auth/me/').data['permissions']
        self.as_(Role.HR)
        hr = self.client.get('/api/auth/me/').data['permissions']
        self.assertEqual({k: v for k, v in hr.items() if k != 'head_branch'},
                         {k: v for k, v in ceo.items() if k != 'head_branch'})
        self.assertTrue(all(v for k, v in hr.items() if k != 'head_branch'))

    def test_hr_reaches_every_area(self):
        self.as_(Role.HR)
        for url in ('/api/leads/', '/api/deals/', '/api/quotes/', '/api/invoices/', '/api/payments/',
                    '/api/finance/transactions/', '/api/finance/commissions/', '/api/audit-log/', '/api/projects/',
                    '/api/tasks/', '/api/accounts/', '/api/users/'):
            r = self.client.get(url)
            self.assertNotIn(r.status_code, (401, 403), url)

    def test_hr_writes_sales_and_finance(self):
        self.as_(Role.HR)
        r = self.client.post('/api/deals/', {'title': 'HR deal', 'branch': 'MEDIA', 'value': '100'})
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/leads/', {'name': 'HR lead', 'source': 'OTHER', 'phone': '0555 00 11 22'})
        self.assertEqual(r.status_code, 201, r.data)
