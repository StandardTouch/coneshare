/**
 * Build API payload and display strings for admin user organization RBAC roles.
 */

export function orgRoleIdsFromUser(user) {
  if (!user) return [];
  if (user.organization_roles?.length) {
    return user.organization_roles.map((r) => r.id);
  }
  if (user.organization_role?.id) {
    return [user.organization_role.id];
  }
  return [];
}

/** @deprecated use orgRoleIdsFromUser */
export function roleSelectionFromUser(user) {
  const ids = orgRoleIdsFromUser(user);
  return ids[0] || '';
}

export function buildRolePayload(roleIds) {
  const ids = Array.isArray(roleIds) ? roleIds.filter(Boolean) : roleIds ? [roleIds] : [];
  return {
    role: 'member',
    organization_role_ids: ids,
    organization_role_id: ids[0] || null,
    role_label_id: null,
  };
}

export function displayRoleNames(user) {
  if (user?.organization_roles?.length) {
    return user.organization_roles.map((r) => r.name).join(', ');
  }
  if (user?.organization_role?.name) {
    return user.organization_role.name;
  }
  if (user?.role_label?.name) {
    return user.role_label.name;
  }
  return '';
}

export function displayRoleName(user, t) {
  const names = displayRoleNames(user);
  if (names) return names;
  return t('admin.roleMember');
}

export function selectableOrgRoles(orgRoles) {
  return (orgRoles || []).filter((r) => r.slug !== 'super_admin' || true);
}

export function rolesForUserMultiSelect(orgRoles, _user) {
  return orgRoles || [];
}