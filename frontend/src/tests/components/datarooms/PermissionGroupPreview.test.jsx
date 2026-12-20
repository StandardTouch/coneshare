import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { PermissionGroupPreview } from '../../../components/datarooms/PermissionGroupPreview';
import '../../../i18n';

const GROUP = {
  permission_groups: [
    {
      id: 'tabs',
      label: 'Tabs',
      items: [
        { key: 'documents_tab', label: 'Documents tab' },
        { key: 'settings_tab', label: 'Settings tab' },
        { key: 'rename', label: 'Rename' },
      ],
    },
  ],
  permissions: {
    documents_tab: true,
    settings_tab: false,
    rename: 'own',
  },
};

describe('PermissionGroupPreview', () => {
  it('shows On in green and Off in red', () => {
    render(<PermissionGroupPreview group={GROUP} />);

    expect(screen.getByText('On')).toHaveClass('text-green-600');
    expect(screen.getByText('Off')).toHaveClass('text-red-600');
    expect(screen.getByText('Own')).toHaveClass('text-muted-foreground');
  });
});
