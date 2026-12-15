from unittest.mock import patch

from django.test import override_settings
from svix.webhooks import WebhookVerificationError

from core.models import Role
from crmapp.models import Contact
from email_inbox.models import EmailAddress, EmailMessage, EmailTemplate, EmailThread
from notifications.models import Notification

from .base import BizloopTestCase


class EmailAddressManagementTests(BizloopTestCase):
    def test_only_ceo_and_hr_manage_addresses(self):
        for role in Role:
            self.as_(role)
            r = self.client.post('/api/email/addresses/', {'address': f'{role.lower()}@bizloop.consulting',
                                                            'role': 'SALES'})
            if role in (Role.CEO, Role.HR):
                self.assertEqual(r.status_code, 201, f'{role}: {r.data}')
            else:
                self.assertEqual(r.status_code, 403, role)

    def test_users_list_only_addresses_they_can_send_from(self):
        sales = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)
        EmailAddress.objects.create(address='ceo@bizloop.consulting', role=Role.CEO)
        EmailAddress.objects.create(address='old@bizloop.consulting', role=Role.SALES, is_active=False)
        self.as_(Role.SALES)
        r = self.client.get('/api/email/addresses/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual([a['id'] for a in r.data], [sales.id])
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/email/addresses/').data, [])


class EmailThreadScopingTests(BizloopTestCase):
    def setUp(self):
        self.sales_address = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)
        self.ceo_address = EmailAddress.objects.create(address='ceo@bizloop.consulting', role=Role.CEO)
        self.sales_thread = EmailThread.objects.create(address=self.sales_address, subject='Deal inquiry',
                                                       last_message_at='2026-12-01T10:00:00Z')
        self.ceo_thread = EmailThread.objects.create(address=self.ceo_address, subject='Partnership',
                                                     last_message_at='2026-12-01T10:00:00Z')

    def test_sales_sees_only_its_own_address(self):
        self.as_(Role.SALES)
        ids = {t['id'] for t in self.client.get('/api/email/threads/').data['results']}
        self.assertEqual(ids, {self.sales_thread.id})

    def test_ceo_and_hr_see_everything(self):
        for role in (Role.CEO, Role.HR):
            self.as_(role)
            ids = {t['id'] for t in self.client.get('/api/email/threads/').data['results']}
            self.assertEqual(ids, {self.sales_thread.id, self.ceo_thread.id}, role)

    def test_contributor_sees_nothing(self):
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/email/threads/').data['results'], [])

    def test_owner_sees_their_personal_address_regardless_of_role(self):
        contrib = self.users[Role.CONTRIBUTOR]
        personal = EmailAddress.objects.create(address='c@bizloop.consulting', owner=contrib)
        thread = EmailThread.objects.create(address=personal, subject='Hi', last_message_at='2026-12-01T10:00:00Z')
        self.as_(Role.CONTRIBUTOR)
        ids = {t['id'] for t in self.client.get('/api/email/threads/').data['results']}
        self.assertEqual(ids, {thread.id})


@override_settings(RESEND_WEBHOOK_SECRET='whsec_test')
class WebhookTests(BizloopTestCase):
    def setUp(self):
        self.address = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)

    @patch('email_inbox.views.Webhook')
    def test_invalid_signature_rejected(self, mock_webhook_cls):
        mock_webhook_cls.return_value.verify.side_effect = WebhookVerificationError('bad sig')
        r = self.client.post('/api/email/webhook/', {}, format='json')
        self.assertEqual(r.status_code, 401)
        self.assertEqual(EmailMessage.objects.count(), 0)

    @patch('email_inbox.views.Webhook')
    def test_non_received_event_ignored(self, mock_webhook_cls):
        mock_webhook_cls.return_value.verify.return_value = {'type': 'email.sent', 'data': {}}
        r = self.client.post('/api/email/webhook/', {}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(EmailMessage.objects.count(), 0)

    @patch('email_inbox.services.fetch_inbound_email')
    @patch('email_inbox.views.Webhook')
    def test_received_email_creates_thread_message_and_notification(self, mock_webhook_cls, mock_fetch):
        mock_webhook_cls.return_value.verify.return_value = {
            'type': 'email.received', 'data': {'email_id': 'em_123'}}
        mock_fetch.return_value = {
            'from': 'client@example.com', 'to': ['sales@bizloop.consulting'], 'subject': 'Quote request',
            'text': 'Hello, can you send me a quote?', 'headers': {'Message-ID': '<m1@example.com>'},
        }
        Contact.objects.create(first_name='Client', email='client@example.com')
        sales_user = self.users[Role.SALES]

        r = self.client.post('/api/email/webhook/', {}, format='json')

        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(EmailMessage.objects.count(), 1)
        msg = EmailMessage.objects.get()
        self.assertEqual(msg.direction, EmailMessage.Direction.IN)
        self.assertEqual(msg.from_address, 'client@example.com')
        self.assertEqual(msg.thread.contact.email, 'client@example.com')
        self.assertTrue(Notification.objects.filter(user=sales_user, title__icontains='Quote request').exists())

    @patch('email_inbox.views.Webhook')
    def test_unconfigured_secret_returns_503(self, mock_webhook_cls):
        with override_settings(RESEND_WEBHOOK_SECRET=''):
            r = self.client.post('/api/email/webhook/', {}, format='json')
        self.assertEqual(r.status_code, 503)


class SendEmailTests(BizloopTestCase):
    def setUp(self):
        self.address = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)

    @patch('email_inbox.views.services.send_email')
    def test_compose_sends_via_resend_and_stores_message(self, mock_send):
        mock_send.return_value = {'id': 'resend-id-1'}
        self.as_(Role.SALES)
        r = self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'client@example.com', 'subject': 'Here is your quote',
            'body': 'Please find the quote attached.',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        mock_send.assert_called_once()
        self.assertEqual(mock_send.call_args.kwargs['from_address'], 'sales@bizloop.consulting')
        msg = EmailMessage.objects.get()
        self.assertEqual(msg.resend_message_id, 'resend-id-1')
        self.assertEqual(msg.direction, EmailMessage.Direction.OUT)
        self.assertEqual(msg.sent_by, self.users[Role.SALES])

    @patch('email_inbox.views.services.send_email')
    def test_cannot_send_from_an_address_you_cannot_see(self, mock_send):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'client@example.com', 'subject': 'x', 'body': 'x',
        }, format='json')
        self.assertEqual(r.status_code, 403)
        mock_send.assert_not_called()

    @patch('email_inbox.views.services.send_email')
    def test_reply_uses_last_inbound_sender(self, mock_send):
        mock_send.return_value = {'id': 'resend-id-2'}
        thread = EmailThread.objects.create(address=self.address, subject='Inquiry', last_message_at='2026-12-01T10:00:00Z')
        EmailMessage.objects.create(thread=thread, direction=EmailMessage.Direction.IN,
                                    from_address='client@example.com', to_addresses=[self.address.address],
                                    subject='Inquiry', body='Hi there')
        self.as_(Role.SALES)
        r = self.client.post(f'/api/email/threads/{thread.id}/reply/', {'body': 'Sure, here it is.'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(mock_send.call_args.kwargs['to'], ['client@example.com'])

    @patch('email_inbox.views.services.send_email')
    def test_signature_is_appended_and_stored(self, mock_send):
        mock_send.return_value = {'id': 'resend-id-3'}
        profile = self.users[Role.SALES].profile
        profile.email_signature = 'Amine\nBizloop Consulting'
        profile.save()
        self.as_(Role.SALES)
        r = self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'client@example.com', 'subject': 'Hello', 'body': 'Body text',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        expected = 'Body text\n\n-- \nAmine\nBizloop Consulting'
        self.assertEqual(mock_send.call_args.kwargs['text'], expected)
        self.assertEqual(EmailMessage.objects.get().body, expected)

    @patch('email_inbox.views.services.send_email')
    def test_no_signature_leaves_body_untouched(self, mock_send):
        mock_send.return_value = {'id': 'resend-id-4'}
        self.as_(Role.SALES)
        self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'client@example.com', 'subject': 'Hello', 'body': 'Body text',
        }, format='json')
        self.assertEqual(mock_send.call_args.kwargs['text'], 'Body text')

    def test_signature_editable_via_me(self):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.patch('/api/auth/me/', {'profile': {'email_signature': 'Sig'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.users[Role.CONTRIBUTOR].profile.__class__.objects.get(
            user=self.users[Role.CONTRIBUTOR]).email_signature, 'Sig')


class EmailTemplateTests(BizloopTestCase):
    def test_everyone_reads_templates(self):
        EmailTemplate.objects.create(name='Follow-up', subject='Following up', body='Hi')
        for role in Role:
            self.as_(role)
            r = self.client.get('/api/email/templates/')
            self.assertEqual(r.status_code, 200, role)
            self.assertEqual(len(r.data), 1, role)

    def test_contributor_cannot_create_others_can(self):
        for role in Role:
            self.as_(role)
            r = self.client.post('/api/email/templates/', {'name': f'T-{role}', 'body': 'x'}, format='json')
            if role == Role.CONTRIBUTOR:
                self.assertEqual(r.status_code, 403, role)
            else:
                self.assertEqual(r.status_code, 201, f'{role}: {r.data}')
                self.assertEqual(r.data['created_by']['id'], self.users[role].id)

    def test_only_ceo_and_hr_delete(self):
        for role in Role:
            t = EmailTemplate.objects.create(name=f'D-{role}', body='x')
            self.as_(role)
            r = self.client.delete(f'/api/email/templates/{t.id}/')
            self.assertEqual(r.status_code, 204 if role in (Role.CEO, Role.HR) else 403, role)
