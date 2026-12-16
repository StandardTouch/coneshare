"""Safety rails so organizations cannot lock out administration."""
from __future__ import annotations


def is_primary_org_admin(user) -> bool:
    """Deprecated alias: super admin retains full in-org access."""
    from permissions_rbac.services import user_is_super_admin

    return user_is_super_admin(user)


def user_has_full_access(user) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if getattr(user, 'is_superuser', False):
        return True
    from permissions_rbac.services import user_is_super_admin

    return user_is_super_admin(user)
