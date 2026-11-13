# Demo data for the browser smoke suite and screenshots. Scratch database ONLY:
#   DJANGO_DEBUG=1 DATABASE_URL=sqlite:///demo.sqlite3 python manage.py migrate && python manage.py bootstrap
#   DJANGO_DEBUG=1 DATABASE_URL=sqlite:///demo.sqlite3 python manage.py shell < scripts/seed_demo.py
# Logins ceo / sales / cto / dev / hr / cmo, password Demo-pass-2026. Refuses to run outside DEBUG.
from django.conf import settings
if not settings.DEBUG:
    raise SystemExit('seed_demo refuses to run unless DJANGO_DEBUG=1 (it creates accounts with a known password).')
from datetime import date, timedelta
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from core.models import Branch, Profile, Role, CompanySettings
from finance.models import MoneyAccount, Category

User = get_user_model()
today = date.today()
def mk(username, first, last, role, branch):
    u, _ = User.objects.get_or_create(username=username, defaults={'first_name': first, 'last_name': last, 'email': f'{username}@demo.dz'})
    u.set_password('Demo-pass-2026'); u.save()
    Profile.objects.filter(user=u).update(role=role, branch=branch, must_change_password=False, job_title=role.title())
    return User.objects.get(pk=u.pk)
ceo = mk('ceo', 'Amine', 'Bensalah', Role.CEO, Branch.GENERAL)
sales = mk('sales', 'Yasmine', 'Hadj', Role.SALES, Branch.GENERAL)
cto = mk('cto', 'Karim', 'Mansouri', Role.CTO, Branch.ENGINEERING)
dev = mk('dev', 'Sofiane', 'Belkacem', Role.CONTRIBUTOR, Branch.ENGINEERING)
mk('hr', 'Nadia', 'Ferhat', Role.HR, Branch.GENERAL)
mk('cmo', 'Lina', 'Cherif', Role.CMO, Branch.MEDIA)

cs = CompanySettings.load() if hasattr(CompanySettings, 'load') else CompanySettings.objects.first()
if cs:
    cs.legal_name = 'ENKIA Digital SARL'; cs.nif = '000116000000000'; cs.nis = '0001160000000'; cs.rc = '16/00-0000000B16'
    cs.address = '12 rue Didouche Mourad, Alger'; cs.save()

bank = MoneyAccount.objects.get_or_create(name='CPA Bank', defaults={'kind': 'BANK'})[0]
cash = MoneyAccount.objects.get_or_create(name='Caisse', defaults={'kind': 'CASH'})[0]

def api(user):
    c = APIClient(HTTP_HOST='localhost'); c.force_authenticate(user); return c
S, C, T = api(sales), api(ceo), api(cto)
def ok(r, what):
    if r.status_code >= 300: print('FAIL', what, r.status_code, str(getattr(r, 'data', r.content))[:300])
    return getattr(r, 'data', {}) or {}

names = [('Pizzeria Oran Express', 'FOOD'), ('Clinique El Shifa', 'HEALTHCARE'), ('مؤسسة النور للتجارة والتوزيع', 'RETAIL'),
         ('Société Algérienne de Transport Maritime et Logistique Internationale', 'TRANSPORT'), ('Atlas Immo', 'REAL_ESTATE'),
         ('Café Les Palmiers', 'FOOD'), ('Studio Kabyle Design', 'MEDIA')]
accounts = []
for n, ind in names:
    accounts.append(ok(S.post('/api/accounts/', {'name': n, 'industry': ind if ind in dict(__import__('crmapp.models', fromlist=['INDCHOICES']).INDCHOICES) else 'FINANCE', 'phone': '0550 12 34 56', 'city': 'Alger', 'email': 'contact@demo.dz'}), 'account'))
for a in accounts[:4]:
    ok(S.post('/api/contacts/', {'first_name': 'Mourad', 'last_name': 'Kaci', 'account': a['id'], 'job_title': 'Gérant', 'phone': '0661 22 33 44', 'email': 'm.kaci@demo.dz'}), 'contact')
    ok(S.post('/api/contacts/', {'first_name': 'سمية', 'last_name': 'بوزيد', 'account': a['id'], 'job_title': 'مديرة'}), 'contact ar')

svc = ok(S.post('/api/services/', {'name': 'Site vitrine', 'unit_price': '90000.00', 'description': 'Landing page'}), 'service')
camp = ok(S.post('/api/campaigns/', {'name': 'Instagram Ramadan', 'channel': 'INSTAGRAM', 'budget': '120000.00', 'start_date': str(today - timedelta(days=30))}), 'campaign')

for i, (n, co, st) in enumerate([('Karim B', 'Oran Pizza', 'NEW'), ('Samira L', 'Salon Rose', 'CONTACTED'), ('Walid T', 'Auto Pièces Sétif', 'QUALIFIED'),
                                  ('نبيل ع', 'مطعم الأصالة', 'NEW'), ('Hakim Z', 'Cabinet Zerrouki', 'DISQUALIFIED')]):
    ok(S.post('/api/leads/', {'name': n, 'company': co, 'phone': '0550000000', 'source': 'INSTAGRAM', 'campaign': camp['id']}), 'lead')

deals = []
for i, (t, st, v) in enumerate([('Refonte site Clinique El Shifa', 'NEGOTIATION', '450000'), ('Application livraison Pizzeria', 'QUOTE_SENT', '780000'),
                                ('Branding Atlas Immo', 'BRIEF', '260000'), ('Boutique en ligne النور', 'CONTACTED', '620000'),
                                ('Campagne Café Les Palmiers', 'NEW', '95000'), ('Site Studio Kabyle', 'WON', '180000'), ('Logistique — plateforme de suivi des conteneurs', 'LOST', '1400000')]):
    d = ok(S.post('/api/deals/', {'title': t, 'account': accounts[i]['id'], 'value': v, 'branch': 'ENGINEERING', 'expected_close': str(today + timedelta(days=10 * i - 15))}), 'deal')
    deals.append(d)
    if st != 'NEW' and d.get('id'):
        r = S.patch(f"/api/deals/{d['id']}/", {'stage': st, **({'lost_reason': 'Budget trop élevé'} if st == 'LOST' else {})}, format='json')
        if r.status_code >= 300: print('stage', st, r.status_code, str(r.data)[:200])

def invoice(acc, amount, issue=True, pay=None, due_days=30, project=None):
    body = {'account': acc['id'], 'tax_rate': '19', 'due_date': str(today + timedelta(days=due_days)),
            'lines': [{'description': 'Développement web', 'quantity': '1', 'unit_price': amount}]}
    if project: body['project'] = project
    inv = ok(S.post('/api/invoices/', body, format='json'), 'invoice')
    if issue and inv.get('id'):
        inv = ok(S.post(f"/api/invoices/{inv['id']}/issue/"), 'issue')
        if pay: ok(S.post('/api/payments/', {'invoice': inv['id'], 'amount': pay, 'money_account': bank.pk, 'date': str(today)}, format='json'), 'pay')
    return inv
for ac, amt, pay, due in [(accounts[0], '120000', '142800', 10), (accounts[1], '450000', '200000', -12), (accounts[2], '90000', None, -30), (accounts[4], '260000', None, 15)]:
    invoice(ac, amt, True, pay, due)
invoice(accounts[5], '95000', False)
q = ok(S.post('/api/quotes/', {'account': accounts[1]['id'], 'deal': deals[0].get('id'), 'tax_rate': '19', 'lines': [{'description': 'Refonte complète', 'quantity': '1', 'unit_price': '450000'}]}, format='json'), 'quote')


p = ok(T.post('/api/projects/', {'name': 'Site Studio Kabyle', 'account': accounts[6]['id'], 'branch': 'ENGINEERING', 'owner': cto.pk, 'status': 'ACTIVE', 'budget': '180000.00', 'due_date': str(today + timedelta(days=20))}), 'project')
p2 = ok(T.post('/api/projects/', {'name': 'Clinique El Shifa — refonte', 'account': accounts[1]['id'], 'branch': 'ENGINEERING', 'owner': cto.pk, 'status': 'PLANNED'}), 'project2')
for i, (t, st, pr) in enumerate([('Maquettes accueil', 'DONE', 'NORMAL'), ('Intégration responsive', 'IN_PROGRESS', 'HIGH'), ('API de réservation', 'REVIEW', 'NORMAL'),
                                  ('Paiement en ligne — passerelle SATIM', 'BLOCKED', 'URGENT'), ('Contenu et traductions', 'TODO', 'NORMAL'), ('Tests de charge', 'BACKLOG', 'NORMAL'),
                                  ('Mise en production et sauvegardes automatiques sur le serveur', 'TODO', 'HIGH')]):
    r = T.post('/api/tasks/', {'title': t, 'project': p['id'], 'assignee': dev.pk, 'priority': pr, 'due_at': (timezone.now() + timedelta(days=i * 3 - 6)).isoformat()}, format='json')
    d = ok(r, 'task')
    if d.get('id') and st != 'BACKLOG': ok(api(dev).patch(f"/api/tasks/{d['id']}/", {'status': st, **({'blocker': 'Attente des accès SATIM'} if st == 'BLOCKED' else {})}, format='json'), 'task status')

cat_exp = Category.objects.filter(kind='EXPENSE').first(); 
for amt, desc in [('3500', 'Hébergement serveur'), ('42000', 'Publicité Instagram'), ('18000', 'Abonnement logiciels')]:
    ok(C.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': amt, 'money_account': cash.pk, 'category': cat_exp.pk, 'description': desc, 'date': str(today)}), 'expense')
ok(C.post('/api/finance/transactions/', {'kind': 'CAPITAL_IN', 'amount': '1500000', 'money_account': bank.pk, 'partner': 'Fondateur'}), 'capital')
ok(C.post('/api/finance/commissions/', {'project': p['id'], 'basis': 'PERCENT_REVENUE', 'contributor': dev.pk, 'rate': '8'}), 'commission')
# The API recomputes invoice due dates, so backdate two open invoices to get overdue examples.
from sales.models import Invoice
for inv in Invoice.objects.filter(status__in=Invoice.OPEN).order_by('id')[:2]:
    Invoice.objects.filter(pk=inv.pk).update(due_date=today - timedelta(days=12 if inv.pk % 2 else 30))
print('seeded')
