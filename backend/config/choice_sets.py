"""Every enum the web app and the MCP read from /api/meta/ (spec 003 §7.1, §8.3).

key -> (TextChoices class, permission flag needed to see the set, or None for everyone). The flags are the keys of
`config.meta.permission_flags()`. Phase 2 moves the editable sets into the database; the keys stay the same.
"""
from core.models import Branch, Role
from crmapp.models import Activity
from delivery.models import Project, Task
from finance.models import Category, Commission, MoneyAccount, RecurringExpense, Transaction
from sales.models import Deal, Invoice, Lead, LeadSource, Payment, Quote

CHOICE_SETS = {
    'deal.stage': (Deal.Stage, None),
    'lead.status': (Lead.Status, None),
    'lead.source': (LeadSource, None),
    'task.status': (Task.Status, None),
    'task.priority': (Task.Priority, None),
    'project.status': (Project.Status, None),
    'activity.type': (Activity.Type, None),
    'role': (Role, None),
    'branch': (Branch, None),
    'quote.status': (Quote.Status, 'sales'),
    'invoice.status': (Invoice.Status, 'sales'),
    'payment.method': (Payment.Method, 'sales'),
    'transaction.kind': (Transaction.Kind, 'finance'),
    'category.kind': (Category.Kind, 'finance'),
    'money_account.kind': (MoneyAccount.Kind, 'finance'),
    'recurring.frequency': (RecurringExpense.Frequency, 'finance'),
    'commission.base': (Commission.Basis, 'finance'),
    'commission.status': (Commission.Status, 'finance'),
}
