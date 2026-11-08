from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Role
from .roles import (CRM_WRITE_ROLES, FINANCE_ROLES, SALES_READ_ROLES, SALES_ROLES, has_role, is_ceo,
                    role_of)


class RolePermission(BasePermission):
    """Read allowed for `read_roles`, write for `write_roles`, delete for `delete_roles`.

    `None` means "any authenticated user".
    """

    read_roles = None
    write_roles = None
    delete_roles = None

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            roles = self.read_roles
        elif request.method == 'DELETE':
            roles = self.delete_roles if self.delete_roles is not None else self.write_roles
        else:
            roles = self.write_roles
        return roles is None or has_role(user, roles)


def role_permission(read=None, write=None, delete=None, name='Generated'):
    return type(f'{name}Permission', (RolePermission,), {
        'read_roles': read, 'write_roles': write, 'delete_roles': delete,
    })


ALL_EXCEPT_CONTRIBUTOR = {r for r in Role if r != Role.CONTRIBUTOR}

CRMPermission = role_permission(read=set(Role), write=CRM_WRITE_ROLES, delete={Role.CEO}, name='CRM')
SalesPermission = role_permission(read=SALES_READ_ROLES, write=SALES_READ_ROLES - {Role.COO},
                                  delete={Role.CEO, Role.SALES}, name='Sales')
FinancePermission = role_permission(read=FINANCE_ROLES, write=FINANCE_ROLES, delete=FINANCE_ROLES,
                                    name='Finance')
CatalogPermission = role_permission(read=None, write=SALES_ROLES, delete=SALES_ROLES, name='Catalog')
CEOOnly = role_permission(read={Role.CEO}, write={Role.CEO}, delete={Role.CEO}, name='CEOOnly')
LookupPermission = role_permission(read=None, write={Role.CEO, Role.COO, Role.SALES}, delete={Role.CEO},
                                   name='Lookup')


class IsCEO(BasePermission):
    def has_permission(self, request, view):
        return is_ceo(request.user)


class IsFinance(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, FINANCE_ROLES)


def can_see_finance(user):
    return role_of(user) in FINANCE_ROLES
