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
