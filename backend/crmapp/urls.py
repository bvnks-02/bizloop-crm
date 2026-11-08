from django.urls import path
from . import views

urlpatterns = [
    # Account endpoints
    path('accounts/', views.AccountAPIView.as_view(), name='account-list'),
    path('accounts/<int:pk>/', views.AccountDetailAPIView.as_view(), name='account-detail'),

    # Contact endpoints
    path('contacts/', views.ContactAPIView.as_view(), name='contact-list'),
    path('contacts/<int:pk>/', views.ContactDetailAPIView.as_view(), name='contact-detail'),

    # Activity endpoints
    path('activities/', views.ActivityAPIView.as_view(), name='activity-list'),
    path('activities/<int:pk>/', views.ActivityDetailAPIView.as_view(), name='activity-detail'),

    # Activity status lookup endpoints
    path('activity-statuses/', views.ActivityStatusAPIView.as_view(), name='activity-status-list'),
    path('activity-statuses/<int:pk>/', views.ActivityStatusDetailAPIView.as_view(), name='activity-status-detail'),

    # Contact source lookup endpoints
    path('contact-sources/', views.ContactSourceAPIView.as_view(), name='contact-source-list'),
    path('contact-sources/<int:pk>/', views.ContactSourceDetailAPIView.as_view(), name='contact-source-detail'),

    # Contact status lookup endpoints
    path('contact-statuses/', views.ContactStatusAPIView.as_view(), name='contact-status-list'),
    path('contact-statuses/<int:pk>/', views.ContactStatusDetailAPIView.as_view(), name='contact-status-detail'),
]
