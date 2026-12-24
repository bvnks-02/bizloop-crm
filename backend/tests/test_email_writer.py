from unittest.mock import patch

from core.models import Role
from crmapp.models import Contact
from email_inbox import rendering, writer
from email_inbox.drafts import opt_out_url
from email_inbox.models import EmailAddress, EmailDraft, EmailMessage, EmailOptOut
from email_inbox.views import SendFailed

from .base import BizloopTestCase

TABLE = 'email;Nom;Document\namina@example.com;Amina;BC-318\nyacine@example.com;Yacine;BC-319'
DRAFT = {'subject': 'Relance BC-318', 'body': 'Bonjour Amina,\n\nLe bon BC-318 est-il prêt ?', 'facts': [], 'missing': []}
GOOD = {'relevant': 0.95, 'invents': 0.02, 'follows': 0.95}


class EmailWriterTests(BizloopTestCase):
    def setUp(self):
        self.address = EmailAddress.objects.create(address='sales@bizloop.consulting', role=Role.SALES)
        self.as_(Role.SALES)

    def batch(self, code=201, **over):
        r = self.client.post('/api/email/draft-batches/', {'prompt': 'Relance polie', 'address': self.address.id, 'table': TABLE, **over}, format='json')
        self.assertEqual(r.status_code, code, r.data)
        return r.data

    def write(self, pk, verdict=GOOD, out=DRAFT, **body):
        with patch('email_inbox.writer.write', return_value=out) as w, \
                patch('email_inbox.writer.judge', side_effect=lambda names, *a, **k: {n: verdict[n] for n in names}):
            r = self.client.post(f'/api/email/drafts/{pk}/write/', body, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        return r.data, w

    def send(self, pk, **kw):
        with patch('email_inbox.views.services.send_email', return_value={'id': 'x'}, **kw) as s:
            return self.client.post(f'/api/email/drafts/{pk}/send/'), s

    def test_contributors_cannot_use_the_writer(self):
        self.as_(Role.CONTRIBUTOR)
        self.batch(code=403)
        self.assertEqual(self.client.get('/api/email/draft-batches/').status_code, 403)

    def test_a_batch_is_private_and_limited_to_addresses_the_person_may_use(self):
        pk = self.batch()['drafts'][0]['id']
        self.as_(Role.CEO)
        self.assertEqual(self.client.get(f'/api/email/drafts/{pk}/').status_code, 404)
        self.as_(Role.CMO)
        self.batch(code=400)

    def test_table_needs_an_email_column_and_valid_addresses(self):
        self.batch(code=400, table='Nom\nAmina')
        self.batch(code=400, table='email,Nom\nnope,Amina')
        self.batch(code=400, table='')

    def test_email_address_and_phone_never_reach_the_ai(self):
        c = Contact.objects.create(first_name='Lina', email='lina@example.com', phone='0555000000', address='Rue X')
        for d in self.batch(contacts=[c.id])['drafts']:
            self.assertNotIn('@', str(d['data']))
            self.assertNotIn('0555000000', str(d['data']))

    def test_good_draft_is_ready_and_doubtful_ones_need_review(self):
        pk = self.batch()['drafts'][0]['id']
        self.assertEqual(self.write(pk)[0]['status'], 'READY')
        d = self.write(pk, {**GOOD, 'invents': 0.9})[0]
        self.assertEqual((d['status'], d['flags']), ('REVIEW', ['INVENTS']))
        self.assertEqual(self.write(pk, {**GOOD, 'follows': 0.4})[0]['flags'], ['OFF_PROMPT'])
        self.assertEqual(self.write(pk, out={**DRAFT, 'missing': ['date']})[0]['status'], 'REVIEW')

    def test_a_failed_check_never_gives_a_ready_draft(self):
        pk = self.batch()['drafts'][0]['id']

        def judge(names, *a, **k):
            if 'relevant' in names:
                return {'relevant': 1.0}
            raise writer.WriterError('down')
        with patch('email_inbox.writer.write', return_value=DRAFT), patch('email_inbox.writer.judge', side_effect=judge):
            d = self.client.post(f'/api/email/drafts/{pk}/write/').data
        self.assertEqual((d['status'], d['flags']), ('REVIEW', ['UNCHECKED']))

    def test_person_not_concerned_is_skipped_before_writing_unless_forced(self):
        pk = self.batch()['drafts'][0]['id']
        d, w = self.write(pk, {**GOOD, 'relevant': 0.05})
        self.assertEqual(d['status'], 'SKIPPED')
        w.assert_not_called()
        self.assertEqual(self.write(pk, {**GOOD, 'relevant': 0.05}, force=True)[0]['status'], 'READY')

    def test_writing_never_sends_and_sending_happens_once(self):
        pk = self.batch()['drafts'][0]['id']
        self.assertEqual(self.send(pk)[0].status_code, 400)
        self.write(pk)
        self.assertEqual(EmailMessage.objects.count(), 0)
        r, s = self.send(pk)
        self.assertEqual((r.status_code, r.data['status']), (200, 'SENT'))
        self.assertIn('Bonjour Amina', s.call_args.kwargs['html'])
        self.assertNotIn('Unsubscribe', s.call_args.kwargs['html'])
        r, s = self.send(pk)
        self.assertEqual(r.status_code, 409)
        s.assert_not_called()
        self.assertEqual(self.client.patch(f'/api/email/drafts/{pk}/', {'body': 'x'}).status_code, 409)

    def test_refused_send_can_be_tried_again(self):
        pk = self.batch()['drafts'][0]['id']
        self.write(pk)
        with patch('email_inbox.drafts.deliver', side_effect=SendFailed('no')):
            self.assertEqual(self.client.post(f'/api/email/drafts/{pk}/send/').status_code, 502)
        self.assertEqual(EmailDraft.objects.get(pk=pk).status, 'READY')

    def test_skipped_draft_is_not_sent(self):
        pk = self.batch()['drafts'][0]['id']
        self.write(pk)
        self.client.post(f'/api/email/drafts/{pk}/skip/')
        self.assertEqual(self.send(pk)[0].status_code, 409)

    def test_prospecting_has_an_unsubscribe_link_that_is_respected(self):
        pk = self.batch(is_prospecting=True)['drafts'][0]['id']
        self.write(pk)
        url = opt_out_url('amina@example.com')
        path = url[url.index('/api/'):]
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(EmailOptOut.objects.count(), 0)  # a scanner opening the link must not unsubscribe anyone
        self.assertEqual(self.client.post(path).status_code, 200)
        self.assertEqual(self.client.post('/api/email/unsubscribe/forged/').status_code, 404)
        self.as_(Role.SALES)
        self.assertEqual(self.send(pk)[0].status_code, 409)
        again = self.batch(is_prospecting=True)
        self.assertEqual(([d['to_address'] for d in again['drafts']], again['skipped_opt_outs']), (['yacine@example.com'], 1))

    def test_every_email_sent_from_the_inbox_uses_the_template(self):
        with patch('email_inbox.views.services.send_email', return_value={'id': 'x'}) as s:
            self.client.post('/api/email/threads/compose/', {'address': self.address.id, 'to': 'a@example.com', 'subject': 'S', 'body': '<b>Bonjour</b>\n\n- un\n- deux'}, format='json')
        html = s.call_args.kwargs['html']
        self.assertIn('&lt;b&gt;Bonjour', html)
        self.assertIn('<li', html)
        self.assertIn('<b>Bonjour', s.call_args.kwargs['text'])

    def test_document_template_escapes_everything(self):
        html = rendering.render('x\n\n-- \n<i>N</i>', kind='DOCUMENT', title='<script>', facts=[['<a>', '<b>']])
        for bad in ('<script>', '<a>', '<i>N', '<b>'):
            self.assertNotIn(bad, html)
