import { useTranslation } from 'react-i18next';
import { orgRoleIdsFromUser } from '../../lib/adminOrgRoles';
import { cn } from '../../lib/utils';

export function RoleMultiSelect({
  user,
  value,
  onChange,
  orgRoles = [],
  disabled = false,
  className,
  id = 'organization-roles',
}) {
  const { t } = useTranslation();
  const selectedIds = value ?? orgRoleIdsFromUser(user);

  const toggle = (roleId) => {
    const next = selectedIds.includes(roleId)
      ? selectedIds.filter((id) => id !== roleId)
      : [...selectedIds, roleId];
    onChange?.({ target: { name: 'organizationRoleIds', value: next } });
  };

  return (
    <div
      id={id}
      role="group"
      aria-label={t('admin.organizationRoles')}
      className={cn(
        'max-h-48 space-y-2 overflow-y-auto rounded-md border border-input p-3',
        disabled && 'opacity-60 pointer-events-none',
        className
      )}
    >
      {orgRoles.map((role) => (
        <label
          key={role.id}
          className="flex cursor-pointer items-center gap-2 text-sm"
        >
          <input
            type="checkbox"
            checked={selectedIds.includes(role.id)}
            disabled={disabled}
            onChange={() => toggle(role.id)}
          />
          <span>{role.name}</span>
        </label>
      ))}
    </div>
  );
}

/** Single-select kept for legacy tests; prefer RoleMultiSelect. */
export function RoleSelect({
  user,
  value,
  onChange,
  orgRoles = [],
  disabled = false,
  className,
  id = 'role',
  name = 'roleSelection',
}) {
  const { t } = useTranslation();
  const selected = value ?? orgRoleIdsFromUser(user)[0] ?? '';

  return (
    <select
      id={id}
      name={name}
      value={selected}
      onChange={onChange}
      disabled={disabled}
      className={className}
    >
      <option value="">{t('admin.roleMember')}</option>
      {orgRoles.map((role) => (
        <option key={role.id} value={role.id}>
          {role.name}
        </option>
      ))}
    </select>
  );
}