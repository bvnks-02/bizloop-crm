"""Global search and dashboard endpoints."""

from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Role
from .permissions import can_see_finance
from .roles import SALES_READ_ROLES, role_of
from .scoping import scope_projects, scope_sales, scope_tasks

PER_TYPE = 6


class SearchView(APIView):
    """One box, every record type the user may see. Each type is capped to keep it fast."""

    def get(self, request):
        from crmapp.models import Account, Contact
        from delivery.models import Project, Task
        from sales.models import Deal, Invoice, Lead
        q = (request.query_params.get('q') or '').strip()
        if len(q) < 2:
            return Response({'query': q, 'results': []})
        user = request.user
        r = role_of(user)
        out = []

        def add(kind, rows, label, sub, link):
            for row in rows:
                out.append({'type': kind, 'id': row.pk, 'label': label(row), 'sub': sub(row), 'link': link(row)})

        if r != Role.CONTRIBUTOR:
            add('account', Account.objects.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
                .only('id', 'name', 'city')[:PER_TYPE], lambda a: a.name, lambda a: a.city, lambda a: f'/accounts/{a.pk}')
            add('contact', Contact.objects.filter(
                Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q)
                | Q(whatsapp__icontains=q)).select_related('account')[:PER_TYPE],
                str, lambda c: c.account.name if c.account_id else c.email, lambda c: f'/contacts/{c.pk}')
        if r in SALES_READ_ROLES:
            add('lead', scope_sales(Lead.objects.filter(
                Q(name__icontains=q) | Q(company__icontains=q) | Q(phone__icontains=q) | Q(handle__icontains=q)), user)
                [:PER_TYPE], lambda l: l.name, lambda l: l.get_status_display(), lambda l: f'/leads/{l.pk}')
            add('deal', scope_sales(Deal.objects.filter(Q(title__icontains=q) | Q(account__name__icontains=q)), user)
                [:PER_TYPE], lambda d: d.title, lambda d: d.get_stage_display(), lambda d: f'/deals/{d.pk}')
        if can_see_finance(user):
            add('invoice', Invoice.objects.filter(Q(number__icontains=q) | Q(account__name__icontains=q))
                .select_related('account')[:PER_TYPE], lambda i: i.number, lambda i: i.account.name,
                lambda i: f'/invoices/{i.pk}')
        add('project', scope_projects(Project.objects.filter(name__icontains=q), user)[:PER_TYPE],
            lambda p: p.name, lambda p: p.get_status_display(), lambda p: f'/projects/{p.pk}')
        add('task', scope_tasks(Task.objects.filter(title__icontains=q), user)[:PER_TYPE],
            lambda t: t.title, lambda t: t.get_status_display(), lambda t: f'/tasks/{t.pk}')
        return Response({'query': q, 'results': out})


class DashboardView(APIView):
    def get(self, request):
        from crmapp.models import Account, Activity, Contact
        from delivery.models import Project, Task
        from sales.models import Deal, Lead
        user = request.user
        r = role_of(user)
        now = timezone.now()
        month_start = timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        data = {'role': r}

        if r != Role.CONTRIBUTOR:
            def count(model, field):
                agg = model.objects.aggregate(total=Count('id'), month=Count('id', filter=Q(**{f'{field}__gte': month_start})))
                return {'total': agg['total'], 'this_month': agg['month']}
            data['counts'] = {
                'accounts': count(Account, 'createdAt'),
                'contacts': count(Contact, 'createdAt'),
                'activities': count(Activity, 'createdAt'),
            }
        if r in SALES_READ_ROLES:
            deals = scope_sales(Deal.objects.all(), user)
            leads = scope_sales(Lead.objects.all(), user)
            open_deals = deals.filter(stage__in=Deal.OPEN_STAGES)
            pipeline = open_deals.aggregate(count=Count('id'), value=Sum('value'))
            won = deals.filter(stage='WON', closed_at__gte=month_start).aggregate(count=Count('id'), value=Sum('value'))
            closed = deals.filter(closed_at__gte=now - timedelta(days=90)).aggregate(
                won=Count('id', filter=Q(stage='WON')), total=Count('id'))
            by_source = list(leads.filter(created_at__gte=now - timedelta(days=90)).values('source').annotate(
                leads=Count('id'), converted=Count('id', filter=Q(status='CONVERTED'))).order_by('-leads'))
            data['sales'] = {
                'open_deals': pipeline['count'], 'pipeline_value': str(pipeline['value'] or 0),
                'won_this_month': won['count'], 'won_value_this_month': str(won['value'] or 0),
                'win_rate_90d': round(closed['won'] * 100 / closed['total']) if closed['total'] else None,
                'new_leads_this_month': leads.filter(created_at__gte=month_start).count(),
                'leads_by_source': by_source,
                'stages': list(open_deals.values('stage').annotate(count=Count('id'), value=Sum('value')).order_by()),
            }
        my_tasks = Task.objects.filter(assignee=user, status__in=Task.OPEN_STATUSES)
        data['my_tasks'] = {
            'open': my_tasks.count(),
            'overdue': my_tasks.filter(due_at__lt=now).count(),
            'blocked': my_tasks.filter(status='BLOCKED').count(),
            'due_today': my_tasks.filter(due_at__date=timezone.localdate()).count(),
            'top': [{'id': t.id, 'title': t.title, 'priority': t.priority, 'status': t.status,
                     'due_at': t.due_at, 'project': t.project.name if t.project_id else None}
                    for t in my_tasks.select_related('project').order_by('due_at')[:6]],
        }
        projects = scope_projects(Project.objects.all(), user)
        data['projects'] = {
            'active': projects.filter(status='ACTIVE').count(),
            'planned': projects.filter(status='PLANNED').count(),
            'overdue': projects.filter(status__in=['PLANNED', 'ACTIVE'], due_date__lt=timezone.localdate()).count(),
        }
        if r in (Role.CEO, Role.COO, Role.HR):
            team = Task.objects.filter(status__in=Task.OPEN_STATUSES)
            data['team_tasks'] = {'open': team.count(), 'overdue': team.filter(due_at__lt=now).count(),
                                  'blocked': team.filter(status='BLOCKED').count()}
        data['follow_ups'] = [
            {'id': a.id, 'title': a.title or a.get_type_display(), 'due_at': a.due_at,
             'contact': str(a.contact) if a.contact_id else None}
            for a in Activity.objects.filter(createdBy=user, is_done=False, due_at__isnull=False,
                                             due_at__lte=now + timedelta(days=7))
            .select_related('contact').order_by('due_at')[:6]]
        if can_see_finance(user):
            from finance import services
            s = services.summary()
            data['finance'] = {k: s[k] for k in ('capital', 'month_income', 'month_expense', 'runway_months',
                                                 'receivable', 'receivable_overdue')}
            data['finance']['budget_alerts'] = len(s['budget_alerts'])
        return Response(data)
