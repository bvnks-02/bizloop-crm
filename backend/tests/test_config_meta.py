"""GET /api/meta/ and the X-Config-Version header (spec 003 §7.2)."""
import gzip

from config import registry
from core.models import Profile, Role

from .base import BizloopTestCase

FLAGS = ['finance', 'sales', 'sales_write', 'crm_write', 'billing', 'delivery_all', 'delivery_manage',
         'people_manage', 'audit', 'approve_payouts', 'ceo']
ALL = set(FLAGS)
HEAD = {'sales', 'sales_write', 'crm_write', 'delivery_manage'}
# Captured from /api/auth/me/ before the flags moved to config.meta (2026-12-16): the move must not change them.
EXPECTED_TRUE = {
    Role.CEO: ALL, Role.HR: ALL,
    Role.COO: {'sales', 'crm_write', 'delivery_all', 'delivery_manage'},
    Role.CTO: HEAD, Role.CMO: HEAD, Role.HEAD_AI: HEAD,
    Role.SALES: {'finance', 'sales', 'sales_write', 'crm_write', 'billing'},
    Role.CONTRIBUTOR: set(),
}
HEAD_BRANCH = {Role.CTO: 'ENGINEERING', Role.CMO: 'MEDIA', Role.HEAD_AI: 'AI'}


class MetaTests(BizloopTestCase):
    URL = '/api/meta/'

    def test_meta_requires_auth(self):
        self.assertEqual(self.client.get(self.URL).status_code, 401)

    def test_me_permissions_unchanged(self):
        for role, true_flags in EXPECTED_TRUE.items():
            self.as_(role)
            perms = self.client.get('/api/auth/me/').data['permissions']
            expected = {f: f in true_flags for f in FLAGS}
            expected['head_branch'] = HEAD_BRANCH.get(role)
            self.assertEqual(perms, expected, role)
            self.assertEqual(self.client.get(self.URL).data['permissions'], expected, role)

    def test_meta_shape_for_sales(self):
        self.as_(Role.SALES)
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.data), {'version', 'user', 'permissions', 'modules', 'choices', 'custom_fields',
                                       'lookups'})
        self.assertEqual(r.data['user']['role'], 'SALES')
        self.assertEqual(r.data['choices']['deal.stage'][5]['code'], 'WON')
        self.assertIn('transaction.kind', r.data['choices'])
        self.assertEqual(r.data['custom_fields'], {})
        self.assertTrue(r.data['modules']['finance'])
        self.assertEqual(r.data['lookups']['contact-statuses'], '/api/contact-statuses/')

    def test_contributor_gets_no_finance_or_sales_sets(self):
        self.as_(Role.CONTRIBUTOR)
        data = self.client.get(self.URL).data
        for key in ('transaction.kind', 'commission.status', 'invoice.status', 'quote.status', 'payment.method'):
            self.assertNotIn(key, data['choices'])
        self.assertIn('task.status', data['choices'])
        self.assertFalse(data['permissions']['finance'])
        self.assertFalse(data['modules']['finance'])

    def test_etag_304(self):
        self.as_(Role.SALES)
        etag = self.client.get(self.URL)['ETag']
        self.assertEqual(self.client.get(self.URL, HTTP_IF_NONE_MATCH=etag).status_code, 304)
        registry.bump()
        registry.reset()
        self.assertEqual(self.client.get(self.URL, HTTP_IF_NONE_MATCH=etag).status_code, 200)

    def test_etag_changes_with_role(self):
        user = self.users[Role.CONTRIBUTOR]
        self.as_(user)
        etag = self.client.get(self.URL)['ETag']
        Profile.objects.filter(user=user).update(role=Role.SALES)
        self.as_(type(user).objects.select_related('profile').get(pk=user.pk))
        r = self.client.get(self.URL, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(r.status_code, 200)
        self.assertIn('invoice.status', r.data['choices'])

    def test_header_on_api_responses(self):
        self.as_(Role.SALES)
        r = self.client.get('/api/accounts/')
        self.assertEqual(r['X-Config-Version'], str(registry.current_version()))


class MetaPerformanceTests(BizloopTestCase):
    def test_meta_queries_and_size(self):
        self.as_(Role.CEO)
        self.client.get('/api/meta/')  # warm the registry
        with self.assertNumQueries(0):  # force_authenticate: no auth query; registry warm: no config query
            r = self.client.get('/api/meta/')
        self.assertEqual(r.status_code, 200)
        self.assertLess(len(gzip.compress(r.content)), 20_000)
