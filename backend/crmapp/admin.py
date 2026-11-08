from django.contrib import admin

from .models import Account, Activity, ActivityStatus, Contact, ContactSource, ContactStatus

admin.site.site_header = 'Bizloop CRM administration'
for m in (Account, Contact, Activity, ActivityStatus, ContactSource, ContactStatus):
    admin.site.register(m)
