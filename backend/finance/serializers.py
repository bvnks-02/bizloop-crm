from decimal import Decimal

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from core.roles import PAYOUT_APPROVER_ROLES, has_role
from core.serializers import UserMiniSerializer

from .models import (Budget, Category, Commission, CommissionPayout, MoneyAccount, RecurringExpense, RecurringProposal,
                     Transaction)


class MoneyAccountSerializer(serializers.ModelSerializer):
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=None)

    class Meta:
        model = MoneyAccount
        fields = ['id', 'name', 'kind', 'opening_balance', 'is_active', 'notes', 'balance', 'created_at']

    def validate_opening_balance(self, value):
        current = self.instance.opening_balance if self.instance else Decimal('0')
        if value != current and not has_role(self.context['request'].user, PAYOUT_APPROVER_ROLES):
            raise PermissionDenied('Only the CEO can set an opening balance.')
        return value


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'kind', 'is_acquisition', 'is_active']


class TransactionSerializer(serializers.ModelSerializer):
    money_account_name = serializers.CharField(source='money_account.name', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True, default=None)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    campaign_name = serializers.CharField(source='campaign.name', read_only=True, default=None)
    created_by = UserMiniSerializer(read_only=True)
    signed_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    source = serializers.SerializerMethodField()

    MANUAL_KINDS = ['INCOME', 'EXPENSE', 'CAPITAL_IN', 'CAPITAL_OUT']

    class Meta:
        model = Transaction
        fields = ['id', 'kind', 'amount', 'signed_amount', 'date', 'money_account', 'money_account_name', 'category',
                  'category_name', 'branch', 'project', 'project_name', 'campaign', 'campaign_name', 'partner',
                  'description', 'receipt', 'voided', 'void_reason', 'voice_transcript', 'source', 'payment',
                  'commission', 'created_by', 'created_at']
        read_only_fields = ['voided', 'void_reason', 'payment', 'commission', 'created_at']

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data['receipt'] = f'/finance/transactions/{obj.pk}/receipt/' if obj.receipt else None
        return data

    def get_source(self, obj):
        if obj.payment_id:
            return 'payment'
        if obj.commission_id:
            return 'commission'
        if obj.refund_id:
            return 'refund'
        if obj.recurring_id:
            return 'recurring'
        if obj.transfer_pair_id:
            return 'transfer'
        return 'manual'

    def validate_kind(self, value):
        if value not in self.MANUAL_KINDS:
            raise serializers.ValidationError('Use the transfer endpoint for transfers.')
        return value

    CAPITAL_KINDS = {'CAPITAL_IN', 'CAPITAL_OUT'}

    def validate(self, attrs):
        kinds = {attrs.get('kind'), getattr(self.instance, 'kind', None)}
        if kinds & self.CAPITAL_KINDS and not has_role(self.context['request'].user, PAYOUT_APPROVER_ROLES):
            raise PermissionDenied('Only the CEO can record capital movements.')
        if self.instance is not None:
            if self.instance.voided:
                raise serializers.ValidationError('A void transaction cannot be edited.')
            if (self.instance.payment_id or self.instance.commission_id or self.instance.refund_id
                    or self.instance.transfer_pair_id):
                # Project, branch, campaign and category drive project revenue and commission bases (B5-06).
                locked = {f for f in ('amount', 'kind', 'money_account', 'date', 'project', 'branch', 'campaign',
                                      'category') if f in attrs and getattr(self.instance, f) != attrs[f]}
                if locked:
                    raise serializers.ValidationError(
                        'This entry was created automatically; change its source (payment, commission or '
                        'transfer) instead.')
        kind = attrs.get('kind', getattr(self.instance, 'kind', None))
        cat = attrs.get('category', getattr(self.instance, 'category', None))
        if cat and kind in ('INCOME', 'EXPENSE') and cat.kind != kind:
            raise serializers.ValidationError({'category': f'Pick a {kind.lower()} category.'})
        if kind == 'EXPENSE' and not cat:
            raise serializers.ValidationError({'category': 'Expenses need a category.'})
        receipt = attrs.get('receipt')
        if receipt:
            from .models import receipt_kind
            if receipt.size > 8 * 1024 * 1024:
                raise serializers.ValidationError({'receipt': 'Receipts must be under 8 MB.'})
            head = receipt.read(16)
            receipt.seek(0)
            kind = receipt_kind(head)
            if kind is None:
                hint = (' iPhone HEIC photos cannot be opened in a browser: pick the photo again from the app, '
                        'or share it as JPEG.' if head[4:12] in (b'ftypheic', b'ftypheix', b'ftypmif1') else '')
                raise serializers.ValidationError({'receipt': 'Upload a JPEG, PNG or WebP photo, or a PDF.' + hint})
            # The stored name ends in the real type, whatever the uploaded name said (audit B5-10).
            receipt.name = f'receipt.{kind}'
        return attrs


class TransferSerializer(serializers.Serializer):
    from_account = serializers.PrimaryKeyRelatedField(queryset=MoneyAccount.objects.filter(is_active=True))
    to_account = serializers.PrimaryKeyRelatedField(queryset=MoneyAccount.objects.filter(is_active=True))
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'))
    date = serializers.DateField()
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)


class RecurringExpenseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    money_account_name = serializers.CharField(source='money_account.name', read_only=True)

    class Meta:
        model = RecurringExpense
        fields = ['id', 'name', 'amount', 'category', 'category_name', 'money_account', 'money_account_name', 'branch',
                  'frequency', 'next_date', 'is_active']

    def validate_category(self, value):
        if value.kind != Category.Kind.EXPENSE:
            raise serializers.ValidationError('Pick an expense category.')
        return value


class BudgetSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Budget
        fields = ['id', 'category', 'category_name', 'monthly_limit', 'alert_percent']


class CommissionPayoutSerializer(serializers.ModelSerializer):
    money_account_name = serializers.CharField(source='money_account.name', read_only=True)

    class Meta:
        model = CommissionPayout
        fields = ['id', 'amount', 'date', 'money_account', 'money_account_name', 'voided', 'void_reason']
        read_only_fields = fields


class CommissionMoneyMixin(serializers.Serializer):
    """Earned so far (follows client cash), paid out, and due now (audit B5-03)."""
    earned = serializers.SerializerMethodField()
    paid_to_date = serializers.SerializerMethodField()
    due = serializers.SerializerMethodField()

    def get_earned(self, obj):
        from .services import compute_commission_amount
        return None if obj.status == Commission.Status.CANCELLED else str(compute_commission_amount(obj))

    def get_paid_to_date(self, obj):
        from .services import commission_paid
        return str(commission_paid(obj))

    def get_due(self, obj):
        from .services import commission_due
        return str(commission_due(obj))


class CommissionSerializer(CommissionMoneyMixin, serializers.ModelSerializer):
    contributor_detail = UserMiniSerializer(source='contributor', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True)
    estimated_amount = serializers.SerializerMethodField()
    payouts = CommissionPayoutSerializer(many=True, read_only=True)

    class Meta:
        model = Commission
        fields = ['id', 'project', 'project_name', 'contributor', 'contributor_detail', 'role_description', 'basis',
                  'rate', 'fixed_amount', 'amount', 'estimated_amount', 'earned', 'paid_to_date', 'due', 'payouts',
                  'status', 'paid_at', 'notes', 'created_by', 'approved_by', 'approved_by_name', 'approved_at',
                  'paid_by', 'created_at']
        # Status moves only through the approve / pay / cancel actions (audit B5-01).
        read_only_fields = ['amount', 'status', 'paid_at', 'created_by', 'approved_by', 'approved_at', 'paid_by',
                            'created_at']

    approved_by_name = serializers.SerializerMethodField()

    def get_approved_by_name(self, obj):
        u = obj.approved_by
        return (u.get_full_name() or u.username) if u else None

    def get_estimated_amount(self, obj):  # kept for older clients; same as `earned`
        from .services import compute_commission_amount
        return str(compute_commission_amount(obj))

    def validate(self, attrs):
        if self.instance and self.instance.status != Commission.Status.PENDING:
            locked = [f for f, v in attrs.items() if f != 'notes' and getattr(self.instance, f) != v]
            if locked:
                raise serializers.ValidationError(
                    {f: f'A {self.instance.get_status_display().lower()} commission cannot be changed; '
                        'cancel it and propose a new one.' for f in locked})
        basis = attrs.get('basis', getattr(self.instance, 'basis', None) or Commission.Basis.PERCENT_REVENUE)
        contributor = attrs.get('contributor', getattr(self.instance, 'contributor', None))
        if self.instance is None and 'rate' not in attrs and basis != Commission.Basis.FIXED and contributor:
            profile = getattr(contributor, 'profile', None)  # prefill from the person's default rate (B5-03)
            attrs['rate'] = profile.default_commission_rate if profile else 0
        rate = attrs.get('rate', getattr(self.instance, 'rate', 0))
        if basis != Commission.Basis.FIXED:
            if not (0 < rate <= 100):
                raise serializers.ValidationError({'rate': 'Enter a percentage between 0 and 100.'})
            project = attrs.get('project', getattr(self.instance, 'project', None))
            others = (Commission.objects.filter(project=project, basis=basis).exclude(status=Commission.Status.CANCELLED)
                      .exclude(pk=getattr(self.instance, 'pk', None)))
            taken = sum((c.rate for c in others), Decimal(0))
            if taken + rate > 100:
                raise serializers.ValidationError(
                    {'rate': f'The commissions on this project would add up to {taken + rate}% of the same base; '
                             f'at most {100 - taken}% is left.'})
        return attrs


class MyCommissionSerializer(CommissionMoneyMixin, serializers.ModelSerializer):
    """A contributor's own view: no internal notes, no other people (audit B5-02)."""
    project_name = serializers.CharField(source='project.name', read_only=True)
    payouts = serializers.SerializerMethodField()

    class Meta:
        model = Commission
        fields = ['id', 'project', 'project_name', 'role_description', 'basis', 'rate', 'fixed_amount', 'status',
                  'earned', 'paid_to_date', 'due', 'payouts', 'created_at']
        read_only_fields = fields

    def get_payouts(self, obj):
        return [{'id': p.id, 'amount': str(p.amount), 'date': p.date} for p in obj.payouts.all() if not p.voided]


class RecurringProposalSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='recurring.name', read_only=True)
    category_name = serializers.CharField(source='recurring.category.name', read_only=True)
    money_account = serializers.IntegerField(source='recurring.money_account_id', read_only=True)
    money_account_name = serializers.CharField(source='recurring.money_account.name', read_only=True)
    decided_by_name = serializers.SerializerMethodField()

    class Meta:
        model = RecurringProposal
        fields = ['id', 'recurring', 'name', 'category_name', 'money_account', 'money_account_name', 'due_date',
                  'amount', 'status', 'skipped_periods', 'transaction', 'decided_by_name', 'decided_at', 'note',
                  'created_at']
        read_only_fields = fields

    def get_decided_by_name(self, obj):
        u = obj.decided_by
        return (u.get_full_name() or u.username) if u else None


class ConfirmRecurringSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'), required=False)
    date = serializers.DateField(required=False)
    money_account = serializers.PrimaryKeyRelatedField(queryset=MoneyAccount.objects.all(), required=False)
