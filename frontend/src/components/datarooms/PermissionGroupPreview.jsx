import { useTranslation } from 'react-i18next';
import { formatPermissionValue } from '../../utils/dataroomPermissions';

function permissionValueClassName(value) {
  const label = formatPermissionValue(value);
  if (label === 'On') return 'font-medium text-green-600 dark:text-green-400';
  if (label === 'Off') return 'font-medium text-red-600 dark:text-red-400';
  return 'text-muted-foreground';
}

export function PermissionGroupPreview({ group }) {
  const { t } = useTranslation();
  if (!group) return null;

  const sections = group.permission_groups || [];
  const permissions = group.permissions || {};

  return (
    <div className="rounded-md border bg-muted/20 p-3 space-y-3">
      <p className="text-xs font-medium text-muted-foreground">
        {t('datarooms.permissionGroupPreview')}
      </p>
      {sections.map((section) => (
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
      ))}
    </div>
  );
}
