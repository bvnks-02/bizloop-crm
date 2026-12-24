from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from core import views as core_views
from core.insights import DashboardView, SearchView
from crmapp import views as crm_views
from delivery import views as delivery_views
from email_inbox.drafts import DraftBatchViewSet, EmailDraftViewSet, UnsubscribeView
from email_inbox.views import (EmailAddressViewSet, EmailAttachmentView, EmailTemplateViewSet, EmailThreadViewSet,
                               ResendWebhookView)
from finance import views as finance_views
from notifications.views import NotificationViewSet
from sales import views as sales_views
from voice.views import VoiceConfirmView, VoiceStatusView, VoiceView

router = DefaultRouter()
# Existing CRM resources (baseline 001)
router.register('accounts', crm_views.AccountViewSet, basename='accounts')
router.register('contacts', crm_views.ContactViewSet, basename='contacts')
router.register('activities', crm_views.ActivityViewSet, basename='activities')
router.register('activity-statuses', crm_views.ActivityStatusViewSet, basename='activity-statuses')
router.register('contact-sources', crm_views.ContactSourceViewSet, basename='contact-sources')
router.register('contact-statuses', crm_views.ContactStatusViewSet, basename='contact-statuses')
# People & audit
router.register('users', core_views.UserViewSet, basename='users')
router.register('audit-log', core_views.AuditLogViewSet, basename='audit-log')
# Sales
router.register('campaigns', sales_views.CampaignViewSet, basename='campaigns')
router.register('services', sales_views.ServiceViewSet, basename='services')
router.register('leads', sales_views.LeadViewSet, basename='leads')
router.register('deals', sales_views.DealViewSet, basename='deals')
router.register('quotes', sales_views.QuoteViewSet, basename='quotes')
router.register('invoices', sales_views.InvoiceViewSet, basename='invoices')
router.register('payments', sales_views.PaymentViewSet, basename='payments')
router.register('credit-notes', sales_views.CreditNoteViewSet, basename='credit-notes')
router.register('refunds', sales_views.RefundViewSet, basename='refunds')
# Delivery
router.register('projects', delivery_views.ProjectViewSet, basename='projects')
router.register('checklist-items', delivery_views.ChecklistItemViewSet, basename='checklist-items')
router.register('tasks', delivery_views.TaskViewSet, basename='tasks')
# Finance
router.register('finance/accounts', finance_views.MoneyAccountViewSet, basename='money-accounts')
router.register('finance/categories', finance_views.CategoryViewSet, basename='categories')
router.register('finance/transactions', finance_views.TransactionViewSet, basename='transactions')
router.register('finance/recurring', finance_views.RecurringExpenseViewSet, basename='recurring')
router.register('finance/recurring-proposals', finance_views.RecurringProposalViewSet, basename='recurring-proposal')
router.register('finance/budgets', finance_views.BudgetViewSet, basename='budgets')
router.register('finance/commissions', finance_views.CommissionViewSet, basename='commissions')
# Notifications
router.register('notifications', NotificationViewSet, basename='notifications')
# Email (sent/received via Resend)
router.register('email/addresses', EmailAddressViewSet, basename='email-addresses')
router.register('email/threads', EmailThreadViewSet, basename='email-threads')
router.register('email/draft-batches', DraftBatchViewSet, basename='email-draft-batches')
router.register('email/drafts', EmailDraftViewSet, basename='email-drafts')
router.register('email/templates', EmailTemplateViewSet, basename='email-templates')

api = [
    path('auth/login/', core_views.LoginView.as_view(), name='login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/me/', core_views.MeView.as_view(), name='me'),
    path('auth/change-password/', core_views.ChangePasswordView.as_view(), name='change-password'),
    path('auth/logout/', core_views.LogoutView.as_view(), name='logout'),
    path('company/', core_views.CompanySettingsView.as_view(), name='company-settings'),
    path('company/logo/', core_views.CompanyLogoView.as_view(), name='company-logo'),
    path('health/', core_views.HealthView.as_view(), name='health'),
    path('search/', SearchView.as_view(), name='search'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('finance/reports/<str:report>/', finance_views.ReportView.as_view(), name='finance-report'),
    path('me/commissions/', finance_views.MyCommissionsView.as_view(), name='my-commissions'),
    path('voice/', VoiceView.as_view(), name='voice'),
    path('voice/status/', VoiceStatusView.as_view(), name='voice-status'),
    path('voice/<int:pk>/confirm/', VoiceConfirmView.as_view(), name='voice-confirm'),
    path('email/webhook/', ResendWebhookView.as_view(), name='email-webhook'),
    path('email/unsubscribe/<str:token>/', UnsubscribeView.as_view(), name='email-unsubscribe'),
    path('email/attachments/<int:pk>/', EmailAttachmentView.as_view(), name='email-attachment'),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('', include(router.urls)),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include(api)),
    # Backwards-compatible token endpoints from the original API
    path('api/token/', core_views.LoginView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh_legacy'),
]

if settings.DEBUG:
    urlpatterns.append(path('media/<path:path>', serve, {'document_root': settings.MEDIA_ROOT}))
