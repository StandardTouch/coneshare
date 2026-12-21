import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { formatPermissionValue } from '../../utils/dataroomPermissions';

function permissionValueClassName(value) {
  const label = formatPermissionValue(value);
  if (label === 'On') return 'font-medium text-green-600 dark:text-green-400';
  if (label === 'Off') return 'font-medium text-red-600 dark:text-red-400';
  return 'text-muted-foreground';
}

function PermissionList({ sections, permissions }) {
  return sections.map((section) => (
    <div key={section.id} className="space-y-1">
      <p className="text-xs font-semibold">{section.label}</p>
      <ul className="space-y-0.5">
        {section.items.map((item) => (
          <li key={item.key} className="flex items-center justify-between text-xs">
            <span>{item.label}</span>
            <span className={permissionValueClassName(permissions[item.key])}>
              {formatPermissionValue(permissions[item.key])}
            </span>
          </li>
        ))}
      </ul>
    </div>
  ));
}

export function PermissionGroupPreview({ group, collapsible = false }) {
  const { t } = useTranslation();
  const [isOpen, setIsOpen] = useState(false);
  if (!group) return null;

  const sections = group.permission_groups || [];
  const permissions = group.permissions || {};

  if (collapsible) {
    return (
      <div className="rounded-md border bg-muted/20">
        <button
          type="button"
          className="flex w-full items-center justify-between p-3 text-left text-xs font-medium text-muted-foreground"
          aria-expanded={isOpen}
          onClick={() => setIsOpen((open) => !open)}
        >
          <span>{t('datarooms.permissionGroupPreview')}</span>
          {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </button>
        {isOpen && (
          <div className="space-y-3 px-3 pb-3">
            <PermissionList sections={sections} permissions={permissions} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="rounded-md border bg-muted/20 p-3 space-y-3">
      <p className="text-xs font-medium text-muted-foreground">
        {t('datarooms.permissionGroupPreview')}
      </p>
      <PermissionList sections={sections} permissions={permissions} />
    </div>
  );
}
