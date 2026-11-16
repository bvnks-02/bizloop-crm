from django.db.models import Q
from rest_framework import serializers

from core.roles import SALES_READ_ROLES, has_role
from core.serializers import RoleFieldsMixin, UserMiniSerializer

from .models import Account, Activity, ActivityStatus, Contact, ContactSource, ContactStatus


class AccountSerializer(RoleFieldsMixin, serializers.ModelSerializer):
    owner_detail = UserMiniSerializer(source='owner', read_only=True)
    createdBy = UserMiniSerializer(read_only=True)
    contacts_count = serializers.IntegerField(read_only=True, default=0)
    activities_count = serializers.IntegerField(read_only=True, default=0)
    last_activity = serializers.DateTimeField(read_only=True, default=None)
    open_deals_value = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=None)
    billing = serializers.SerializerMethodField()

    class Meta:
        model = Account
        fields = ['id', 'name', 'email', 'phone', 'industry', 'website', 'address', 'city', 'legal_name', 'nif',
                  'nis', 'rc', 'ai', 'billing_address', 'description',
                  'owner', 'owner_detail', 'createdBy', 'createdAt', 'updatedAt', 'isActive',
                  'contacts_count', 'activities_count', 'last_activity', 'open_deals_value', 'billing']
        read_only_fields = ['createdAt', 'updatedAt']

    def get_billing(self, obj) -> dict | None:
        """What this client was invoiced, has paid and still owes. Finance roles, detail page only."""
        from core.roles import FINANCE_ROLES
        request, view = self.context.get('request'), self.context.get('view')
        if not request or getattr(view, 'action', None) != 'retrieve' or not has_role(request.user, FINANCE_ROLES):
            return None
        from django.db.models import DecimalField, ExpressionWrapper, F, Sum
        from django.db.models.functions import Coalesce

        from sales.models import Invoice
        money = DecimalField(max_digits=14, decimal_places=2)
        net = ExpressionWrapper(F('total') - F('amount_credited'), output_field=money)
        due = ExpressionWrapper(F('total') - F('amount_credited') - F('amount_paid'), output_field=money)
        total = lambda expr, **kw: Coalesce(Sum(expr, **kw), 0, output_field=money)  # noqa: E731
        issued = Invoice.objects.filter(account=obj).exclude(status__in=[Invoice.Status.DRAFT, Invoice.Status.VOID])
        return {k: str(v) for k, v in issued.aggregate(
            invoiced=total(net), paid=total('amount_paid'),
            outstanding=total(due, filter=Q(status__in=Invoice.OPEN)),
            overdue=total(due, filter=Invoice.overdue_q())).items()}

    LEGAL_FIELDS = {'legal_name', 'nif', 'nis', 'rc', 'ai', 'billing_address'}

    def restricted_fields(self, user):
        # Billing identity and pipeline value are for sales and finance only.
        from core.roles import FINANCE_ROLES
        hidden = set() if has_role(user, SALES_READ_ROLES) else {'open_deals_value'} | self.LEGAL_FIELDS
        return hidden if has_role(user, FINANCE_ROLES) else hidden | {'billing'}


class ContactSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    source_name = serializers.CharField(source='source.status', read_only=True, default=None)
    status_name = serializers.CharField(source='status.status', read_only=True, default=None)
    owner_detail = UserMiniSerializer(source='owner', read_only=True)
    createdBy = UserMiniSerializer(read_only=True)
    last_activity = serializers.DateTimeField(read_only=True, default=None)
    activities_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Contact
        fields = ['id', 'first_name', 'last_name', 'full_name', 'job_title', 'account', 'account_name', 'email',
                  'phone', 'whatsapp', 'instagram', 'address', 'description', 'source', 'source_name', 'status',
                  'status_name', 'owner', 'owner_detail', 'createdBy', 'createdAt', 'updatedAt', 'isActive',
                  'last_activity', 'activities_count']
        read_only_fields = ['createdAt', 'updatedAt']

    def validate(self, attrs):
        first = attrs.get('first_name', getattr(self.instance, 'first_name', None))
        last = attrs.get('last_name', getattr(self.instance, 'last_name', None))
        email = attrs.get('email', getattr(self.instance, 'email', ''))
        phone = attrs.get('phone', getattr(self.instance, 'phone', None))
        if not any([first, last, email, phone]):
            raise serializers.ValidationError('Give the contact at least a name, an email or a phone number.')
        return attrs


class ActivitySerializer(serializers.ModelSerializer):
    contact_name = serializers.SerializerMethodField()
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    deal_title = serializers.CharField(source='deal.title', read_only=True, default=None)
    lead_name = serializers.CharField(source='lead.name', read_only=True, default=None)
    status_name = serializers.CharField(source='status.status', read_only=True, default=None)
    createdBy = UserMiniSerializer(read_only=True)

    class Meta:
        model = Activity
        fields = ['id', 'type', 'title', 'description', 'occurred_at', 'duration_minutes', 'due_at', 'is_done',
                  'status', 'status_name', 'contact', 'contact_name', 'account', 'account_name', 'deal',
                  'deal_title', 'lead', 'lead_name', 'createdBy', 'createdAt']
        read_only_fields = ['createdAt']

    def get_contact_name(self, obj):
        return str(obj.contact) if obj.contact_id else None

    def validate(self, attrs):
        desc = attrs.get('description', getattr(self.instance, 'description', None))
        title = attrs.get('title', getattr(self.instance, 'title', ''))
        if not (desc or title):
            raise serializers.ValidationError({'description': 'Description is required.'})
        self._check_scope(attrs)
        return attrs

    def _check_scope(self, attrs):
        """Links may only point at records the user can see (audit B3-04)."""
        from core.scoping import scope_sales
        from sales.models import Deal, Lead
        from .views import contributor_account_ids
        user = self.context['request'].user
        visible = {
            'deal': lambda: scope_sales(Deal.objects.all(), user) if has_role(user, SALES_READ_ROLES)
            else Deal.objects.none(),
            'lead': lambda: scope_sales(Lead.objects.all(), user) if has_role(user, SALES_READ_ROLES)
            else Lead.objects.none(),
        }
        from core.models import Role
        from core.roles import role_of
        if role_of(user) == Role.CONTRIBUTOR:
            ids = contributor_account_ids(user)
            visible['account'] = lambda: Account.objects.filter(pk__in=ids)
            visible['contact'] = lambda: Contact.objects.filter(account_id__in=ids)
        errors = {}
        for name, qs in visible.items():
            obj = attrs.get(name)
            if obj is not None and not qs().filter(pk=obj.pk).exists():
                errors[name] = 'Not found.'
        if errors:
            raise serializers.ValidationError(errors)


class ActivityStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityStatus
        fields = '__all__'


class ContactSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactSource
        fields = '__all__'


class ContactStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactStatus
        fields = '__all__'
