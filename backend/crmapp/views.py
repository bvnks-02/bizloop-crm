from django.db.models import Count, DecimalField, OuterRef, Q, Subquery, Sum
from rest_framework import viewsets

from core.audit import AuditMixin
from core.csvio import CSVExportMixin, CSVImportMixin
from core.models import Role
from core.permissions import CRMPermission, LookupPermission
from core.roles import SALES_READ_ROLES, has_role, role_of
from core.scoping import scope_activities

from .models import Account, Activity, ActivityStatus, Contact, ContactSource, ContactStatus
from .serializers import (AccountSerializer, ActivitySerializer, ActivityStatusSerializer, ContactSerializer,
                          ContactSourceSerializer, ContactStatusSerializer)


def contributor_account_ids(user):
    from delivery.models import Project
    return Project.objects.filter(Q(members=user) | Q(owner=user) | Q(tasks__assignee=user)).values('account_id')


class CRMViewSet(AuditMixin, CSVExportMixin, viewsets.ModelViewSet):
    permission_classes = [CRMPermission]

    def get_create_kwargs(self):
        return {'createdBy': self.request.user}


class AccountViewSet(CSVImportMixin, CRMViewSet):
    serializer_class = AccountSerializer
    search_fields = ['name', 'email', 'phone', 'city', 'website']
    filterset_fields = ['industry', 'isActive', 'owner', 'city']
    ordering_fields = ['name', 'createdAt', 'last_activity']
    ordering = ['-createdAt']
    csv_fields = ['id', 'name', 'email', 'phone', 'industry', 'website', 'address', 'city', 'description',
                  'isActive', 'createdAt']

    def get_queryset(self):
        last = Activity.objects.filter(account=OuterRef('pk')).order_by('-occurred_at').values('occurred_at')[:1]
        from sales.models import Deal
        open_value = (Deal.objects.filter(account=OuterRef('pk'), stage__in=Deal.OPEN_STAGES)
                      .values('account').annotate(s=Sum('value')).values('s')[:1])
        qs = Account.objects.select_related('owner', 'createdBy').annotate(
            contacts_count=Count('lead_account_contacts', distinct=True),
            last_activity=Subquery(last),
        )
        if has_role(self.request.user, SALES_READ_ROLES):  # pipeline value is sales data (audit V1-26)
            qs = qs.annotate(open_deals_value=Subquery(open_value,
                                                        output_field=DecimalField(max_digits=14, decimal_places=2)))
        if self.action == 'retrieve':
            qs = qs.annotate(activities_count=Count('activities', distinct=True))
        if role_of(self.request.user) == Role.CONTRIBUTOR:
            qs = qs.filter(pk__in=contributor_account_ids(self.request.user))
        return qs


    def perform_destroy(self, instance):
        # Contacts and activities point at the account with SET_NULL; deleting would silently orphan the
        # client's history (audit B3-06). Archive instead.
        if instance.lead_account_contacts.exists() or instance.activities.exists():
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'detail': 'This account has contacts or history. Mark it inactive instead.'})
        super().perform_destroy(instance)


class ContactViewSet(CSVImportMixin, CRMViewSet):
    serializer_class = ContactSerializer
    search_fields = ['first_name', 'last_name', 'email', 'phone', 'whatsapp', 'instagram', 'account__name']
    filterset_fields = ['account', 'isActive', 'source', 'status', 'owner']
    ordering_fields = ['first_name', 'last_name', 'createdAt', 'last_activity']
    ordering = ['-createdAt']
    csv_fields = ['id', 'first_name', 'last_name', 'job_title', 'email', 'phone', 'whatsapp', 'instagram',
                  'address', 'description', 'account', 'isActive', 'createdAt']

    def get_queryset(self):
        last = Activity.objects.filter(contact=OuterRef('pk')).order_by('-occurred_at').values('occurred_at')[:1]
        qs = Contact.objects.select_related('account', 'createdBy', 'owner', 'source', 'status').annotate(
            last_activity=Subquery(last))
        if self.action == 'retrieve':
            qs = qs.annotate(activities_count=Count('activity'))
        if role_of(self.request.user) == Role.CONTRIBUTOR:
            qs = qs.filter(account_id__in=contributor_account_ids(self.request.user))
        return qs


class ActivityViewSet(CRMViewSet):
    serializer_class = ActivitySerializer
    search_fields = ['title', 'description', 'contact__first_name', 'contact__last_name', 'account__name']
    filterset_fields = {'type': ['exact'], 'contact': ['exact'], 'account': ['exact'], 'deal': ['exact'],
                        'lead': ['exact'], 'is_done': ['exact'], 'due_at': ['gte', 'lte', 'isnull'],
                        'occurred_at': ['gte', 'lte'], 'createdBy': ['exact']}
    ordering_fields = ['occurred_at', 'due_at', 'createdAt']
    ordering = ['-occurred_at']
    csv_fields = ['id', 'type', 'title', 'description', 'occurred_at', 'due_at', 'is_done', 'contact', 'account']

    def get_queryset(self):
        qs = Activity.objects.select_related('contact', 'account', 'deal', 'lead', 'status', 'createdBy')
        return scope_activities(qs, self.request.user)


class ActivityStatusViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [LookupPermission]
    queryset = ActivityStatus.objects.all()
    serializer_class = ActivityStatusSerializer
    pagination_class = None


class ContactSourceViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [LookupPermission]
    queryset = ContactSource.objects.all()
    serializer_class = ContactSourceSerializer
    pagination_class = None


class ContactStatusViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [LookupPermission]
    queryset = ContactStatus.objects.all()
    serializer_class = ContactStatusSerializer
    pagination_class = None
