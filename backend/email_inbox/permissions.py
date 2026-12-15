from django.db.models import Q

from core.models import Role
from core.permissions import ALL_EXCEPT_CONTRIBUTOR, role_permission
from core.roles import FULL_ACCESS_ROLES, role_of

# Managing the address routing table (who owns sales@, support@, ...) is CEO/HR only; reading is
# open so the compose form can list the addresses a user may send from (rows scoped by visible_addresses).
EmailAddressPermission = role_permission(read=None, write={Role.CEO}, delete={Role.CEO}, name='EmailAddress')

# Reading/sending mail is open to any authenticated user; which addresses they can see is
# decided per-row by scope_email_threads below (same two-layer pattern as core/scoping.py).
EmailPermission = role_permission(read=None, write=None, name='Email')

# Shared templates: everyone can use them, staff above contributor can author, CEO/HR delete.
EmailTemplatePermission = role_permission(read=None, write=ALL_EXCEPT_CONTRIBUTOR, delete={Role.CEO},
                                          name='EmailTemplate')


def scope_email_threads(qs, user):
    r = role_of(user)
    if r in FULL_ACCESS_ROLES:
        return qs
    return qs.filter(Q(address__role=r) | Q(address__owner=user)).distinct()


def visible_addresses(user):
    from .models import EmailAddress

    r = role_of(user)
    qs = EmailAddress.objects.filter(is_active=True)
    if r in FULL_ACCESS_ROLES:
        return qs
    return qs.filter(Q(role=r) | Q(owner=user))
