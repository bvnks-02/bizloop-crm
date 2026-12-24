import shutil
import tempfile
from unittest.mock import patch

from django.test import override_settings
from svix.webhooks import WebhookVerificationError

from core.models import Role
from crmapp.models import Contact
from email_inbox.models import EmailAddress, EmailAttachment, EmailMessage, EmailTemplate, EmailThread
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


def inbound(**over):
    """A received email shaped like Resend's GET /emails/receiving/{id} response."""
    data = {'from': 'client@example.com', 'to': ['sales@bizloop.consulting'], 'cc': [], 'subject': 'Quote',
            'text': 'Hello', 'html': None, 'message_id': '<in-1@example.com>',
            'headers': {'from': 'Client Name <client@example.com>'}, 'attachments': []}
    data.update(over)
    return data


@override_settings(RESEND_WEBHOOK_SECRET='whsec_test')
class WebmailTests(BizloopTestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        media_override = override_settings(MEDIA_ROOT=media)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.address = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)
        patcher = patch('email_inbox.views.Webhook')
        self.addCleanup(patcher.stop)
        patcher.start().return_value.verify.side_effect = lambda body, headers: self.event
        self.event = None

    def receive(self, email_id, full, attachments=None, files=None):
        self.event = {'type': 'email.received', 'data': {'email_id': email_id}}
        with patch('email_inbox.services.fetch_inbound_email', return_value=full), \
                patch('email_inbox.services.list_inbound_attachments', return_value=attachments or []), \
                patch('email_inbox.services.download_attachment', side_effect=lambda url: (files or {}).get(url)):
            r = self.client.post('/api/email/webhook/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        return r

    def thread_with_inbound(self, **over):
        self.receive('em_seed', inbound(**over))
        return EmailThread.objects.get()

    def test_reply_to_a_website_enquiry_reaches_the_visitor(self):
        contact = Contact.objects.create(first_name='Amina', email='amina@example.com')
        self.receive('em_site', inbound(**{'from': 'site@bizloop.consulting', 'reply_to': ['Amina@example.com'],
                                           'subject': 'Site web : Amina Haddad (Exemple SARL)',
                                           'headers': {'from': 'Site Bizloop <site@bizloop.consulting>'}}))
        msg = EmailMessage.objects.get()
        self.assertEqual((msg.from_address, msg.from_name), ('amina@example.com', 'Amina Haddad (Exemple SARL)'))
        self.assertEqual(msg.thread.contact, contact)
        self.as_(Role.SALES)
        with patch('email_inbox.views.services.send_email', return_value={'id': 'out-1'}) as send:
            r = self.client.post(f'/api/email/threads/{msg.thread_id}/reply/', {'body': 'Bonjour'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(send.call_args.kwargs['to'], ['amina@example.com'])

    def test_website_enquiry_without_a_valid_reply_to_keeps_its_sender(self):
        self.receive('em_site', inbound(**{'from': 'site@bizloop.consulting', 'reply_to': ['nonsense'],
                                           'headers': {'from': 'Site Bizloop <site@bizloop.consulting>'}}))
        self.assertEqual(EmailMessage.objects.get().from_address, 'site@bizloop.consulting')

    def test_reply_to_from_any_other_sender_does_not_change_the_sender(self):
        self.receive('em_other', inbound(reply_to=['someone-else@example.com']))
        self.assertEqual(EmailMessage.objects.get().from_address, 'client@example.com')

    def test_reply_to_our_email_joins_the_same_thread_by_subject_and_sender(self):
        self.as_(Role.SALES)
        with patch('email_inbox.views.services.send_email', return_value={'id': 'out-1'}):
            self.client.post('/api/email/threads/compose/', {
                'address': self.address.id, 'to': 'client@example.com', 'subject': 'Your quote', 'body': 'Attached.',
            }, format='json')
        thread = EmailThread.objects.get()
        thread.folder = EmailThread.Folder.ARCHIVE
        thread.save()
        self.receive('em_1', inbound(subject='RE: Your quote', text='Thanks!'))
        self.assertEqual(EmailThread.objects.count(), 1)
        thread.refresh_from_db()
        self.assertEqual(thread.messages.count(), 2)
        self.assertFalse(thread.is_read)
        self.assertEqual(thread.folder, EmailThread.Folder.INBOX)

    def test_same_subject_from_a_stranger_starts_a_new_thread(self):
        self.thread_with_inbound()
        self.receive('em_2', inbound(**{'from': 'other@example.com', 'headers': {}, 'subject': 'Re: Quote',
                                        'message_id': '<x@y>'}))
        self.assertEqual(EmailThread.objects.count(), 2)

    def test_in_reply_to_header_threads_even_when_subject_changes(self):
        thread = self.thread_with_inbound()
        self.receive('em_2', inbound(subject='Something else', message_id='<in-2@example.com>',
                                     headers={'in-reply-to': '<in-1@example.com>'}))
        self.assertEqual(EmailThread.objects.count(), 1)
        self.assertEqual(thread.messages.count(), 2)

    def test_retried_webhook_is_stored_once(self):
        self.receive('em_dup', inbound())
        self.receive('em_dup', inbound())
        self.assertEqual(EmailMessage.objects.count(), 1)

    def test_html_body_sender_name_and_cc_recipient(self):
        self.receive('em_1', inbound(to=['someone@elsewhere.com'], cc=['sales@bizloop.consulting'], text=None,
                                     html='<p>Hi <b>there</b></p>'))
        msg = EmailMessage.objects.get()
        self.assertEqual(msg.body_html, '<p>Hi <b>there</b></p>')
        self.assertEqual(msg.from_name, 'Client Name')
        self.assertEqual(msg.thread.address, self.address)

    def test_mail_to_unknown_address_is_dropped(self):
        self.receive('em_1', inbound(to=['nobody@bizloop.consulting']))
        self.assertEqual(EmailMessage.objects.count(), 0)

    def test_attachments_are_stored_and_only_downloadable_by_people_who_see_the_thread(self):
        self.receive('em_1', inbound(attachments=[{'id': 'a1'}]),
                     attachments=[{'filename': 'quote.pdf', 'download_url': 'https://cdn/a1'}],
                     files={'https://cdn/a1': b'%PDF-1.4 test'})
        att = EmailAttachment.objects.get()
        self.assertEqual((att.filename, att.size), ('quote.pdf', 13))
        self.as_(Role.SALES)
        r = self.client.get(f'/api/email/attachments/{att.id}/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('attachment;', r['Content-Disposition'])
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4 test')
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get(f'/api/email/attachments/{att.id}/').status_code, 404)

    def test_opening_marks_read_and_boxes_and_counts(self):
        thread = self.thread_with_inbound()
        self.as_(Role.SALES)
        counts = self.client.get('/api/email/threads/counts/').data
        self.assertEqual((counts['inbox'], counts['unread']), (1, 1))
        self.client.get(f'/api/email/threads/{thread.id}/messages/')
        thread.refresh_from_db()
        self.assertTrue(thread.is_read)
        self.client.post(f'/api/email/threads/{thread.id}/flags/', {'is_starred': True, 'folder': 'ARCHIVE'},
                         format='json')
        ids = lambda box: [t['id'] for t in self.client.get('/api/email/threads/', {'box': box}).data['results']]
        self.assertEqual(ids('inbox'), [])
        self.assertEqual(ids('archive'), [thread.id])
        self.assertEqual(ids('starred'), [thread.id])
        self.assertEqual(ids('sent'), [])

    def test_bulk_and_delete_forever_only_from_trash(self):
        thread = self.thread_with_inbound()
        self.as_(Role.SALES)
        r = self.client.delete(f'/api/email/threads/{thread.id}/delete-forever/')
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/email/threads/bulk/', {'ids': [thread.id], 'folder': 'TRASH'}, format='json')
        self.assertEqual(r.data['updated'], 1)
        self.assertEqual(self.client.delete(f'/api/email/threads/{thread.id}/delete-forever/').status_code, 204)
        self.assertFalse(EmailThread.objects.exists())

    def test_people_outside_the_mailbox_cannot_flag_or_bulk_change_it(self):
        thread = self.thread_with_inbound()
        self.as_(Role.CONTRIBUTOR)
        r = self.client.post(f'/api/email/threads/{thread.id}/flags/', {'folder': 'TRASH'}, format='json')
        self.assertEqual(r.status_code, 404)
        r = self.client.post('/api/email/threads/bulk/', {'ids': [thread.id], 'folder': 'TRASH'}, format='json')
        self.assertEqual(r.data['updated'], 0)

    def test_search_finds_text_inside_messages(self):
        self.thread_with_inbound(text='Budget is 1.2M DZD')
        self.as_(Role.SALES)
        self.assertEqual(len(self.client.get('/api/email/threads/', {'search': '1.2M'}).data['results']), 1)
        self.assertEqual(len(self.client.get('/api/email/threads/', {'search': 'nothing-like-it'}).data['results']), 0)

    @patch('email_inbox.views.services.send_email', return_value={'id': 'out'})
    def test_reply_all_threads_headers_and_skips_our_own_address(self, mock_send):
        thread = self.thread_with_inbound(cc=['boss@example.com', 'sales@bizloop.consulting'])
        self.as_(Role.SALES)
        r = self.client.post(f'/api/email/threads/{thread.id}/reply/', {'body': 'Sure', 'reply_all': True},
                             format='json')
        self.assertEqual(r.status_code, 201, r.data)
        kw = mock_send.call_args.kwargs
        self.assertEqual(kw['to'], ['client@example.com'])
        self.assertEqual(kw['cc'], ['boss@example.com'])
        self.assertEqual(kw['headers']['In-Reply-To'], '<in-1@example.com>')
        self.assertEqual(kw['subject'], 'Re: Quote')

    @patch('email_inbox.views.services.send_email', return_value={'id': 'out'})
    def test_follow_up_without_an_answer_goes_to_the_original_recipients(self, mock_send):
        self.as_(Role.SALES)
        self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'a@example.com, b@example.com', 'cc': 'c@example.com',
            'subject': 'Proposal', 'body': 'Here it is.'}, format='json')
        thread = EmailThread.objects.get()
        r = self.client.post(f'/api/email/threads/{thread.id}/reply/', {'body': 'Any news?'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        kw = mock_send.call_args.kwargs
        self.assertEqual((kw['to'], kw['cc']), (['a@example.com', 'b@example.com'], ['c@example.com']))

    @patch('email_inbox.views.services.send_email', return_value={'id': 'out'})
    def test_compose_with_cc_bcc_and_an_uploaded_attachment(self, mock_send):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.as_(Role.SALES)
        r = self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'client@example.com', 'cc': 'x@example.com', 'bcc': 'y@example.com',
            'subject': 'Docs', 'body': 'See attached',
            'attachments': [SimpleUploadedFile('plan.txt', b'plan')]}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        kw = mock_send.call_args.kwargs
        self.assertEqual((kw['cc'], kw['bcc']), (['x@example.com'], ['y@example.com']))
        self.assertEqual(kw['attachments'], [('plan.txt', b'plan')])
        self.assertEqual(r.data['attachments'][0]['filename'], 'plan.txt')

    def test_compose_rejects_bad_addresses(self):
        self.as_(Role.SALES)
        r = self.client.post('/api/email/threads/compose/', {
            'address': self.address.id, 'to': 'not-an-email', 'subject': 's', 'body': 'b'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('to', r.data)

    @patch('email_inbox.views.services.send_email', return_value={'id': 'out'})
    def test_forward_quotes_the_original_and_carries_its_attachments(self, mock_send):
        self.receive('em_1', inbound(attachments=[{'id': 'a1'}]),
                     attachments=[{'filename': 'spec.pdf', 'download_url': 'https://cdn/a1'}],
                     files={'https://cdn/a1': b'spec'})
        thread = EmailThread.objects.get()
        self.as_(Role.SALES)
        r = self.client.post(f'/api/email/threads/{thread.id}/forward/', {'to': 'team@example.com', 'body': 'FYI'},
                             format='json')
        self.assertEqual(r.status_code, 201, r.data)
        kw = mock_send.call_args.kwargs
        self.assertEqual(kw['subject'], 'Fwd: Quote')
        self.assertIn('---------- Forwarded message ----------', kw['text'])
        self.assertIn('Client Name <client@example.com>', kw['text'])
        self.assertEqual(kw['attachments'], [('spec.pdf', b'spec')])

    def test_resend_refusal_is_a_clear_502_and_nothing_is_stored(self):
        import requests
        refused = requests.Response()
        refused.status_code, refused.reason, refused._content = 403, 'Forbidden', b'{"message": "Domain not verified"}'
        self.as_(Role.SALES)
        with patch('email_inbox.services.requests.post', return_value=refused):
            r = self.client.post('/api/email/threads/compose/', {
                'address': self.address.id, 'to': 'client@example.com', 'subject': 's', 'body': 'b'}, format='json')
        self.assertEqual(r.status_code, 502)
        self.assertIn('Domain not verified', r.data['detail'])
        self.assertFalse(EmailThread.objects.exists())

    def test_html_only_preview_is_readable_text(self):
        self.thread_with_inbound(text=None, html='<style>p{color:red}</style><h2>AI trends</h2><p>Three &amp; more</p>'
                                                 '<script>alert(1)</script>')
        self.as_(Role.SALES)
        preview = self.client.get('/api/email/threads/').data['results'][0]['last_message']['body']
        self.assertEqual(preview, 'AI trends Three & more')
