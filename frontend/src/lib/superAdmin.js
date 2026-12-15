export function isSuperAdmin(user) {
  return Boolean(user?.is_super_admin);
}