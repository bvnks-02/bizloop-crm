"""Map extracted words (names) to database ids and build a form-ready draft."""

from datetime import date, datetime

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from core.models import Role
from core.permissions import can_see_finance
from core.roles import role_of
from core.scoping import scope_projects

User = get_user_model()


def _first(qs):
    return qs.values('id', 'name').first() if hasattr(qs.model, 'name') else None


def _match_name(model, field, text, extra=None, qs=None):
    """Match inside `qs` (the user's scoped queryset) so names cannot be probed (audit B8-01)."""
    if not text:
        return None
    qs = model.objects.all() if qs is None else qs
    if extra:
        qs = qs.filter(**extra)
    exact = qs.filter(**{f'{field}__iexact': text.strip()}).values('id', field).first()
    if exact:
        return {'id': exact['id'], 'label': exact[field]}
    for word in sorted(text.split(), key=len, reverse=True):
        if len(word) < 3:
            continue
        hit = qs.filter(**{f'{field}__icontains': word}).values('id', field).first()
        if hit:
            return {'id': hit['id'], 'label': hit[field]}
    return None


def _parse_date(value):
    if not value:
        return None
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(str(value)[:16], fmt)
        except ValueError:
            continue
    return None


def _user(text):
    if not text:
        return None
    t = text.strip()
    qs = User.objects.filter(is_active=True)
    u = qs.filter(Q(first_name__iexact=t) | Q(username__iexact=t) | Q(last_name__iexact=t)).first()
    if not u and ' ' in t:
        first, last = t.split(' ', 1)
        u = qs.filter(first_name__iexact=first, last_name__iexact=last).first()
    return {'id': u.id, 'label': u.get_full_name() or u.username} if u else None


def build_draft(data, user):
    from crmapp.models import Contact
    from delivery.models import Project, Task
    from finance.models import Category, MoneyAccount
    from sales.models import LeadSource, Service

    intent = data.get('intent', 'unknown')
    d = _parse_date(data.get('due'))
    on = _parse_date(data.get('date'))
    draft = {'intent': intent, 'fields': {}, 'matches': {}, 'warnings': []}
    f, m = draft['fields'], draft['matches']

    if intent in ('expense', 'income'):
        if not can_see_finance(user):
            draft['intent'] = 'unknown'
            draft['warnings'].append('Only the CEO and Sales can record money.')
            return draft
        kind = 'EXPENSE' if intent == 'expense' else 'INCOME'
        f['kind'] = kind
        if data.get('amount') is not None:
            f['amount'] = f'{float(data["amount"]):.2f}'
        f['date'] = (on.date() if on else timezone.localdate()).isoformat()
        f['description'] = data.get('description') or ''
        cat = _match_name(Category, 'name', data.get('category'), {'kind': kind, 'is_active': True})
        if cat:
            f['category'] = cat['id']
            m['category'] = cat
        acc_word = (data.get('account') or '').lower()
        acc = _match_name(MoneyAccount, 'name', acc_word, {'is_active': True})
        if not acc and acc_word:
            kind_map = {'cash': 'CASH', 'bank': 'BANK', 'ccp': 'CCP', 'baridimob': 'CCP', 'wallet': 'WALLET'}
            k = next((v for w, v in kind_map.items() if w in acc_word), None)
            if k:
                row = MoneyAccount.objects.filter(kind=k, is_active=True).values('id', 'name').first()
                acc = row and {'id': row['id'], 'label': row['name']}
        if acc:
            f['money_account'] = acc['id']
            m['money_account'] = acc
        proj = _match_name(Project, 'name', data.get('project'), qs=scope_projects(Project.objects.all(), user))
        if proj:
            f['project'] = proj['id']
            m['project'] = proj
        if 'amount' not in f:
            draft['warnings'].append('No amount heard — please enter it.')
    elif intent == 'lead':
        f['name'] = data.get('name') or data.get('company') or ''
        f['company'] = data.get('company') or ''
        f['phone'] = data.get('phone') or ''
        f['notes'] = data.get('description') or ''
        src = (data.get('source') or '').upper().replace(' ', '_')
        if src in LeadSource.values:
            f['source'] = src
        svc = _match_name(Service, 'name', data.get('service'), {'is_active': True})
        if svc:
            f['interest'] = svc['id']
            m['interest'] = svc
    elif intent == 'activity':
        f['type'] = data.get('activity_type') or 'NOTE'
        f['title'] = data.get('title') or ''
        f['description'] = data.get('description') or ''
        if d:
            f['due_at'] = timezone.make_aware(d).isoformat() if timezone.is_naive(d) else d.isoformat()
        name = data.get('contact')
        if name:
            parts = name.split()
            q = Q(first_name__iexact=parts[0])
            if len(parts) > 1:
                q &= Q(last_name__iexact=' '.join(parts[1:]))
            contacts = Contact.objects.all()
            if role_of(user) == Role.CONTRIBUTOR:
                from crmapp.views import contributor_account_ids
                contacts = contacts.filter(account_id__in=contributor_account_ids(user))
            c = contacts.filter(q).first() or contacts.filter(first_name__icontains=parts[0]).first()
            if c:
                f['contact'] = c.id
                m['contact'] = {'id': c.id, 'label': str(c)}
            else:
                draft['warnings'].append(f'No contact named "{name}" found.')
    elif intent == 'task':
        f['title'] = data.get('title') or data.get('description') or ''
        f['priority'] = data.get('priority') or 'NORMAL'
        if d:
            f['due_at'] = timezone.make_aware(d).isoformat() if timezone.is_naive(d) else d.isoformat()
        who = _user(data.get('assignee'))
        f['assignee'] = who['id'] if who else user.id
        m['assignee'] = who or {'id': user.id, 'label': user.get_full_name() or user.username}
        proj = _match_name(Project, 'name', data.get('project'), qs=scope_projects(Project.objects.all(), user))
        if proj:
            f['project'] = proj['id']
            m['project'] = proj
    elif intent == 'task_update':
        tasks = Task.objects.filter(assignee=user, status__in=Task.OPEN_STATUSES)
        t = _match_name(Task, 'title', data.get('title') or data.get('description'),
                        {'assignee': user, 'status__in': Task.OPEN_STATUSES})
        if not t and tasks.count() == 1:
            only = tasks.first()
            t = {'id': only.id, 'label': only.title}
        if t:
            f['task'] = t['id']
            m['task'] = t
        else:
            draft['warnings'].append('Could not tell which task — pick it below.')
        for k in ('status', 'progress', 'blocker'):
            if data.get(k) is not None:
                f[k] = data[k]
    return draft
