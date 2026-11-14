"""Role helpers. All permission decisions go through these functions (constitution I)."""

from .models import HEAD_BRANCH, Role

# Roles with every permission the CEO has (the user asked for HR to have full access, 2026-11-12).
FULL_ACCESS_ROLES = {Role.CEO, Role.HR}

FINANCE_ROLES = FULL_ACCESS_ROLES | {Role.SALES}
SALES_ROLES = FULL_ACCESS_ROLES | {Role.SALES}
SALES_READ_ROLES = FULL_ACCESS_ROLES | {Role.SALES, Role.COO, Role.CTO, Role.CMO, Role.HEAD_AI}
CRM_WRITE_ROLES = FULL_ACCESS_ROLES | {Role.COO, Role.SALES, Role.CTO, Role.CMO, Role.HEAD_AI}
DELIVERY_GLOBAL_ROLES = FULL_ACCESS_ROLES | {Role.COO}
DELIVERY_MANAGE_ROLES = FULL_ACCESS_ROLES | {Role.COO}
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
    """True for anyone with CEO-level access (CEO and HR)."""
    return role_of(user) in FULL_ACCESS_ROLES


def has_role(user, roles):
    r = role_of(user)
    # Full-access roles pass every check the CEO passes.
    return r in roles or (r in FULL_ACCESS_ROLES and Role.CEO in roles)
