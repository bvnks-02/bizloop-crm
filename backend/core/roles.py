"""Role helpers. All permission decisions go through these functions (constitution I)."""

from .models import HEAD_BRANCH, Role

FINANCE_ROLES = {Role.CEO, Role.SALES}
SALES_ROLES = {Role.CEO, Role.SALES}
SALES_READ_ROLES = {Role.CEO, Role.SALES, Role.COO, Role.CTO, Role.CMO, Role.HEAD_AI}
CRM_WRITE_ROLES = {Role.CEO, Role.COO, Role.SALES, Role.CTO, Role.CMO, Role.HEAD_AI}
DELIVERY_GLOBAL_ROLES = {Role.CEO, Role.COO, Role.HR}
DELIVERY_MANAGE_ROLES = {Role.CEO, Role.COO}
BRANCH_HEAD_ROLES = set(HEAD_BRANCH)
# Approving and paying commissions, moving capital and setting opening balances (decision D2, audit B5-01).
PAYOUT_APPROVER_ROLES = {Role.CEO}


def role_of(user):
    if not user or not user.is_authenticated:
        return None
    profile = getattr(user, 'profile', None)
    if profile is None:
        return Role.CEO if user.is_superuser else Role.CONTRIBUTOR
    if user.is_superuser:
        return Role.CEO
    return profile.role


def head_branch_of(user):
    return HEAD_BRANCH.get(role_of(user))


def is_ceo(user):
    return role_of(user) == Role.CEO


def has_role(user, roles):
    return role_of(user) in roles
