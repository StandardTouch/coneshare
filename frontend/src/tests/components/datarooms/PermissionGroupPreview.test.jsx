import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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

  it('keeps permissions closed when collapsible until the toggle is pressed', async () => {
    const user = userEvent.setup();
    render(<PermissionGroupPreview group={GROUP} collapsible />);

    expect(screen.queryByText('Documents tab')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /this group can/i }));
    expect(screen.getByText('Documents tab')).toBeInTheDocument();
  });
});
