"""What /api/meta/ returns: the signed-in user's view of the configuration (spec 003 §7.2)."""
from core.models import Role
from core.roles import (CRM_WRITE_ROLES, DELIVERY_GLOBAL_ROLES, DELIVERY_MANAGE_ROLES, FINANCE_ROLES,
                        PAYOUT_APPROVER_ROLES, SALES_READ_ROLES, SALES_ROLES, has_role, head_branch_of, is_ceo,
                        role_of)

from . import registry
from .choice_sets import CHOICE_SETS

LOOKUPS = {
    'contact-statuses': '/api/contact-statuses/',
    'contact-sources': '/api/contact-sources/',
    'activity-statuses': '/api/activity-statuses/',
}


def permission_flags(user):
    """The capability flags the web app gates screens with (`Gate perm=…`). Phase 3 computes them from the grid."""
    r = role_of(user)
    return {
        'finance': r in FINANCE_ROLES,
        'sales': r in SALES_READ_ROLES,
        'sales_write': r in (SALES_READ_ROLES - {Role.COO}),
        'crm_write': r in CRM_WRITE_ROLES,
        'billing': r in SALES_ROLES,
        'delivery_all': r in DELIVERY_GLOBAL_ROLES,
        'delivery_manage': r in DELIVERY_MANAGE_ROLES or head_branch_of(user) is not None,
        'people_manage': is_ceo(user),
        'audit': is_ceo(user),
        'approve_payouts': has_role(user, PAYOUT_APPROVER_ROLES),
        'ceo': is_ceo(user),
        'head_branch': head_branch_of(user),
    }


def _plain(option):
    return {**option, 'label': dict(option['label'])}


def build_meta(user, snapshot=None):
    snap = snapshot or registry.get()
    flags = permission_flags(user)
    profile = getattr(user, 'profile', None)
    return {
        'version': snap.version,
        'user': {'id': user.pk, 'role': role_of(user), 'branch': getattr(profile, 'branch', None)},
        'permissions': flags,
        'modules': {'sales': True, 'delivery': True, 'finance': flags['finance'], 'voice': True, 'email': True},
        'choices': {key: [_plain(o) for o in options] for key, options in snap.choices.items()
                    if CHOICE_SETS[key][1] is None or flags.get(CHOICE_SETS[key][1])},
        'custom_fields': {},
        'lookups': dict(LOOKUPS),
    }


def etag(user, snapshot, suffix=''):
    profile = getattr(user, 'profile', None)
    return f'"{snapshot.version}-{user.pk}-{role_of(user)}-{getattr(profile, "branch", "")}{suffix}"'
