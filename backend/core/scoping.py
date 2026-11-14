"""Row-level scoping by role and branch (constitution I)."""

from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

from .models import Role
from .roles import FULL_ACCESS_ROLES, head_branch_of, role_of

GLOBAL_SALES = FULL_ACCESS_ROLES | {Role.SALES, Role.COO}


def scope_sales(qs, user):
    r = role_of(user)
    if r in GLOBAL_SALES:
        return qs
    branch = head_branch_of(user)
    if branch:
        return qs.filter(Q(branch=branch) | Q(owner=user))
    return qs.none()


def check_branch_write(user, branch):
    """Branch heads may only write records in their own branch."""
    r = role_of(user)
    if r in GLOBAL_SALES:
        return
    hb = head_branch_of(user)
    if hb and branch == hb:
        return
    raise PermissionDenied('You can only manage records in your own branch.')


def scope_activities(qs, user):
    """An activity on a deal or lead is visible only to who can see that deal or lead (audit B3-03)."""
    r = role_of(user)
    if r in GLOBAL_SALES:
        return qs
    q = Q(createdBy=user)
    no_sales_parent = Q(deal__isnull=True, lead__isnull=True)
    hb = head_branch_of(user)
    if r == Role.CONTRIBUTOR:
        from crmapp.views import contributor_account_ids
        q |= no_sales_parent & Q(account_id__in=contributor_account_ids(user))
    else:
        q |= no_sales_parent
    if hb:
        q |= Q(deal__branch=hb) | Q(deal__owner=user) | Q(lead__branch=hb) | Q(lead__owner=user)
    return qs.filter(q)


def scope_projects(qs, user):
    r = role_of(user)
    if r in {Role.CEO, Role.COO, Role.HR}:
        return qs
    q = Q(owner=user) | Q(members=user)
    hb = head_branch_of(user)
    if hb:
        q |= Q(branch=hb)
    return qs.filter(q).distinct()


def scope_tasks(qs, user):
    r = role_of(user)
    if r in {Role.CEO, Role.COO, Role.HR}:
        return qs
    q = Q(assignee=user) | Q(reviewer=user) | Q(project__owner=user) | Q(created_by=user)
    hb = head_branch_of(user)
    if hb:
        q |= Q(branch=hb)
    return qs.filter(q)
