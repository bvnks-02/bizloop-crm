import io
from decimal import Decimal, InvalidOperation

from django.db import transaction as db_transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from core.audit import AuditLog, AuditMixin, record, snapshot
from core.csvio import CSVExportMixin
from core.permissions import FinancePermission, IsFinance
from core.roles import PAYOUT_APPROVER_ROLES, has_role

from . import services
from .models import (Budget, Category, Commission, MoneyAccount, RecurringExpense, RecurringProposal, Transaction,
                     account_balances)
from .serializers import (BudgetSerializer, CategorySerializer, CommissionSerializer, MoneyAccountSerializer,
                          ConfirmRecurringSerializer, RecurringExpenseSerializer, RecurringProposalSerializer,
                          TransactionSerializer, TransferSerializer)


class FinanceViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [FinancePermission]


class MoneyAccountViewSet(FinanceViewSet):
    serializer_class = MoneyAccountSerializer
    queryset = MoneyAccount.objects.all()
    pagination_class = None

    def list(self, request, *args, **kwargs):
        balances = account_balances()
        data = self.get_serializer(self.filter_queryset(self.get_queryset()), many=True).data
        for row in data:
            row['balance'] = str(services.q2(balances.get(row['id'])))
        return Response(data)

    def retrieve(self, request, *args, **kwargs):
        data = self.get_serializer(self.get_object()).data
        data['balance'] = str(services.q2(account_balances().get(data['id'])))  # was null on retrieve (B5-13)
        return Response(data)

    def perform_destroy(self, instance):
        if instance.transactions.exists():
            raise serializers.ValidationError('This account has transactions; deactivate it instead.')
        super().perform_destroy(instance)


class CategoryViewSet(FinanceViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    filterset_fields = ['kind', 'is_active']
    pagination_class = None

    def perform_destroy(self, instance):
        if instance.transactions.exists():
            raise serializers.ValidationError('This category is in use; deactivate it instead.')
        super().perform_destroy(instance)


class TransactionViewSet(CSVExportMixin, FinanceViewSet):
    serializer_class = TransactionSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    search_fields = ['description', 'partner', 'category__name', 'project__name']
    filterset_fields = {'kind': ['exact', 'in'], 'money_account': ['exact'], 'category': ['exact'],
                        'branch': ['exact'], 'project': ['exact'], 'campaign': ['exact'], 'voided': ['exact'],
                        'date': ['gte', 'lte']}
    ordering_fields = ['date', 'amount', 'created_at']
    csv_fields = ['id', 'date', 'kind', 'amount', 'money_account', 'category', 'branch', 'project', 'campaign',
                  'partner', 'description', 'voided', 'void_reason']
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        return Transaction.objects.select_related('money_account', 'category', 'project', 'campaign', 'created_by')

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    @extend_schema(description='Body: {reason} (required). Payment and commission transactions are voided from their own record instead.')
    @action(detail=True, methods=['post'])
    def void(self, request, pk=None):
        tx = self.get_object()
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'reason': 'A reason is required.'}, status=400)
        if tx.payment_id:
            return Response({'detail': 'Void the client payment instead.'}, status=400)
        if tx.commission_id:
            return Response({'detail': 'Commission payouts cannot be voided here.'}, status=400)
        if tx.refund_id:
            return Response({'detail': 'Client refunds cannot be voided here.'}, status=400)
        services.void_transaction(tx, reason)
        record(request.user, AuditLog.Action.VOID, tx, {'reason': reason})
        return Response(self.get_serializer(tx).data)

    @action(detail=True, methods=['get'])
    def receipt(self, request, pk=None):
        """Receipts are private: served only to finance roles, never from a public folder."""
        tx = self.get_object()
        if not tx.receipt:
            return Response(status=404)
        from django.conf import settings
        from django.http import FileResponse
        from urllib.parse import quote
        ext = tx.receipt.name.rsplit('.', 1)[-1].lower() if '.' in tx.receipt.name else 'bin'
        filename = f'receipt-{tx.pk}.{ext}'
        if settings.USE_X_ACCEL_REDIRECT:
            # Older uploads kept their original (possibly Arabic) names: percent-encode so nginx resolves them.
            resp = HttpResponse()
            resp['X-Accel-Redirect'] = quote(f'/protected-media/{tx.receipt.name}')
            resp['Content-Type'] = ''
            resp['Content-Disposition'] = f'inline; filename="{filename}"'
            return resp
        return FileResponse(tx.receipt.open('rb'), filename=filename)

    @extend_schema(description='Body: {from_account, to_account, amount, date (YYYY-MM-DD), description?}. Creates the two linked transactions.')
    @action(detail=False, methods=['post'])
    def transfer(self, request):
        s = TransferSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            out, inn = services.transfer(d['from_account'], d['to_account'], d['amount'], d['date'], request.user,
                                         d.get('description', ''))
        except ValueError as e:
            return Response({'detail': str(e)}, status=400)
        record(request.user, AuditLog.Action.CREATE, out, snapshot(out))
        record(request.user, AuditLog.Action.CREATE, inn, snapshot(inn))
        return Response(self.get_serializer(out).data, status=201)

    @action(detail=False, methods=['get'], url_path='export-xlsx')
    def export_xlsx(self, request):
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        ws = wb.create_sheet('Transactions')
        ws.append(['Date', 'Kind', 'Amount (DA)', 'Signed (DA)', 'Account', 'Category', 'Branch', 'Project',
                   'Campaign', 'Partner', 'Description', 'Void', 'Void reason'])
        for t in self.filter_queryset(self.get_queryset()).iterator(chunk_size=500):
            ws.append([t.date, t.get_kind_display(), t.amount, t.signed_amount, t.money_account.name,  # Decimal, B5-13
                       t.category.name if t.category_id else '', t.branch, t.project.name if t.project_id else '',
                       t.campaign.name if t.campaign_id else '', t.partner, t.description, t.voided, t.void_reason])
        buf = io.BytesIO()
        wb.save(buf)
        resp = HttpResponse(buf.getvalue(),
                            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        resp['Content-Disposition'] = 'attachment; filename="bizloop-transactions.xlsx"'
        return resp


class RecurringExpenseViewSet(FinanceViewSet):
    serializer_class = RecurringExpenseSerializer
    queryset = RecurringExpense.objects.select_related('category', 'money_account')
    pagination_class = None

    @extend_schema(description='No body. Creates the proposals for recurring expenses that fell due.')
    @action(detail=False, methods=['post'])
    def run(self, request):
        return Response({'created': len(services.run_recurring())})


class RecurringProposalViewSet(viewsets.ReadOnlyModelViewSet):
    """Recurring expenses that fell due, waiting for someone to confirm they were paid (audit B5-05)."""
    permission_classes = [FinancePermission]
    serializer_class = RecurringProposalSerializer
    queryset = RecurringProposal.objects.select_related('recurring__category', 'recurring__money_account',
                                                        'decided_by')
    filterset_fields = ['status', 'recurring']

    @extend_schema(description='Body: {amount?, date?, money_account?}. Records the expense.')
    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        s = ConfirmRecurringSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            proposal, tx = services.confirm_recurring(self.get_object(), request.user, amount=d.get('amount'),
                                                      on_date=d.get('date'), money_account=d.get('money_account'))
        except ValueError as e:
            return Response({'detail': str(e)}, status=400)
        record(request.user, AuditLog.Action.CREATE, tx, snapshot(tx))
        record(request.user, AuditLog.Action.UPDATE, proposal, {'status': ['PENDING', 'CONFIRMED']})
        return Response(self.get_serializer(self.get_queryset().get(pk=proposal.pk)).data)

    @extend_schema(description='Body: {reason} (required).')
    @action(detail=True, methods=['post'])
    def skip(self, request, pk=None):
        note = (request.data.get('reason') or '').strip()
        if not note:
            return Response({'reason': 'A reason is required.'}, status=400)
        try:
            proposal = services.skip_recurring(self.get_object(), request.user, note)
        except ValueError as e:
            return Response({'detail': str(e)}, status=400)
        record(request.user, AuditLog.Action.UPDATE, proposal, {'status': ['PENDING', 'SKIPPED'], 'reason': note})
        return Response(self.get_serializer(self.get_queryset().get(pk=proposal.pk)).data)


class BudgetViewSet(FinanceViewSet):
    serializer_class = BudgetSerializer
    queryset = Budget.objects.select_related('category')
    pagination_class = None

    @extend_schema(description='Spent vs budget per category for the current period.')
    @action(detail=False, methods=['get'])
    def status(self, request):
        return Response(services.budget_status())


class CommissionViewSet(FinanceViewSet):
    serializer_class = CommissionSerializer
    filterset_fields = ['status', 'project', 'contributor']
    search_fields = ['project__name', 'contributor__first_name', 'contributor__username']

    def get_queryset(self):
        qs = (Commission.objects.select_related('project', 'contributor', 'approved_by')
              .prefetch_related('payouts__money_account'))
        return services.with_commission_bases(qs) if self.action in ('list', 'retrieve') else qs

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def perform_create(self, serializer):
        super().perform_create(serializer)
        c = serializer.instance
        c.amount = services.compute_commission_amount(c)
        c.save(update_fields=['amount'])

    def perform_update(self, serializer):
        super().perform_update(serializer)
        c = serializer.instance
        c.amount = services.compute_commission_amount(c)
        c.save(update_fields=['amount'])

    def perform_destroy(self, instance):
        if instance.status == Commission.Status.PAID or instance.payouts.exists():
            raise serializers.ValidationError('A commission with payouts cannot be deleted; cancel it instead.')
        super().perform_destroy(instance)

    def _check_approver(self, c):
        """Only the CEO approves or pays, and never a commission of their own (decision D2)."""
        if not has_role(self.request.user, PAYOUT_APPROVER_ROLES):
            raise PermissionDenied('Only the CEO can approve or pay commissions.')
        if c.contributor_id == self.request.user.pk:
            raise PermissionDenied('Nobody can approve or pay their own commission.')

    def _locked(self, pk):
        return Commission.objects.select_for_update(of=('self',)).select_related('project', 'contributor').get(pk=pk)

    @extend_schema(description='No body. Only a PENDING commission; CEO only.')
    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        self._check_approver(self.get_object())
        with db_transaction.atomic():
            c = self._locked(pk)
            if c.status != Commission.Status.PENDING:
                return Response({'detail': f'Only a pending commission can be approved (this one is '
                                           f'{c.get_status_display().lower()}).'}, status=400)
            c.amount = services.compute_commission_amount(c)
            c.status = Commission.Status.APPROVED
            c.approved_by = request.user
            c.approved_at = timezone.now()
            c.save(update_fields=['amount', 'status', 'approved_by', 'approved_at'])
            record(request.user, AuditLog.Action.UPDATE, c, {'status': ['PENDING', 'APPROVED'],
                                                              'amount': str(c.amount)})
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(description='Body: {reason} (required).')
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'reason': 'A reason is required.'}, status=400)
        with db_transaction.atomic():
            c = self._locked(self.get_object().pk)
            if c.status not in (Commission.Status.PENDING, Commission.Status.APPROVED):
                return Response({'detail': 'Only a pending or approved commission can be cancelled.'}, status=400)
            if c.payouts.filter(voided=False).exists():
                return Response({'detail': 'This commission has payouts; reverse them before cancelling.'}, status=400)
            if c.status == Commission.Status.APPROVED and not has_role(request.user, PAYOUT_APPROVER_ROLES):
                raise PermissionDenied('Only the CEO can cancel an approved commission.')
            before = c.status
            c.status = Commission.Status.CANCELLED
            c.save(update_fields=['status'])
            record(request.user, AuditLog.Action.UPDATE, c, {'status': [before, 'CANCELLED'], 'reason': reason})
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(description='Body: {money_account (id), amount?}. Marks paid and creates the expense.')
    @action(detail=True, methods=['post'])
    def pay(self, request, pk=None):
        self._check_approver(self.get_object())
        account = get_object_or_404(MoneyAccount, pk=request.data.get('money_account'))
        amount = request.data.get('amount') or None
        if amount is not None:
            try:
                amount = Decimal(str(amount))
            except (InvalidOperation, ValueError):
                amount = None
            if amount is None or not amount.is_finite():
                return Response({'amount': 'Enter an amount.'}, status=400)
        with db_transaction.atomic():
            c = self._locked(pk)
            before = c.status
            try:
                payout, tx = services.pay_commission(c, account, request.user, amount=amount)
            except ValueError as e:
                return Response({'detail': str(e)}, status=400)
            record(request.user, AuditLog.Action.UPDATE, c, {'status': [before, c.status], 'payout': str(payout.amount)})
            record(request.user, AuditLog.Action.CREATE, tx, snapshot(tx))
        from core.formatting import money
        from notifications.service import notify
        notify(c.contributor, f'Commission paid: {money(payout.amount)}', c.project.name, link='/profile')
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(description='Body: {payout (id), reason}. CEO only.')
    @action(detail=True, methods=['post'])
    def reverse(self, request, pk=None):
        """Reverse one payout (wrong account or amount): CEO only, reason required (audit B5-04)."""
        self._check_approver(self.get_object())
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'reason': 'A reason is required.'}, status=400)
        with db_transaction.atomic():
            c = self._locked(pk)
            payout = c.payouts.select_for_update().filter(pk=request.data.get('payout')).first()
            if payout is None:
                return Response({'payout': 'Choose a payout of this commission.'}, status=400)
            before = c.status
            try:
                services.reverse_payout(payout, request.user, reason)
            except ValueError as e:
                return Response({'detail': str(e)}, status=400)
            record(request.user, AuditLog.Action.UPDATE, c, {'status': [before, c.status], 'reversed_payout':
                                                              [payout.pk, str(payout.amount)], 'reason': reason})
            tx = Transaction.objects.get(commission_payout=payout)
            record(request.user, AuditLog.Action.UPDATE, tx, {'voided': [False, True], 'reason': reason})
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)


class MyCommissionsView(APIView):
    """Every signed-in person sees their own commissions and payouts, nobody else's (audit B5-02)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .serializers import MyCommissionSerializer
        qs = services.with_commission_bases(
            Commission.objects.filter(contributor=request.user).select_related('project').prefetch_related('payouts'))
        return Response(MyCommissionSerializer(qs, many=True).data)


class ReportView(APIView):
    permission_classes = [IsFinance]

    def get(self, request, report):
        start, end = services.default_range(request)
        if report == 'summary':
            data = services.summary()
        elif report == 'pnl':
            data = services.pnl(start, end)
        elif report == 'cashflow':
            data = services.cashflow(start, end)
        elif report == 'categories':
            data = services.by_category(start, end, request.query_params.get('kind', 'EXPENSE'))
        elif report == 'branches':
            data = services.by_branch(start, end)
        elif report == 'acquisition':
            data = services.acquisition_cost(start, end)
        elif report == 'projects':
            data = services.projects_report()
        else:
            return Response({'detail': 'Unknown report.'}, status=404)
        return Response({'start': start, 'end': end, 'data': data})
