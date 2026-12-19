import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { AdminDataroomPermissionsPage } from '../../pages/AdminDataroomPermissionsPage';
import * as api from '../../services/api';
import '../../i18n';

vi.mock('../../services/api', () => ({
  getDataroomPermissionGroups: vi.fn(),
  createDataroomPermissionGroup: vi.fn(),
  updateDataroomPermissionGroup: vi.fn(),
  deleteDataroomPermissionGroup: vi.fn(),
}));

vi.mock('../../contexts/BrandingProvider', () => ({
  useBranding: () => ({ roleLabelsEnabled: false }),
}));

describe('AdminDataroomPermissionsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getDataroomPermissionGroups.mockResolvedValue({
      data: [
        {
          id: 'g1',
          name: 'Viewer',
          slug: 'viewer',
          description: 'View only',
          is_system: true,
          permissions: { documents_tab: true, rename: 'off' },
          permission_groups: [
            {
              id: 'tabs',
              label: 'Tabs',
              items: [{ key: 'documents_tab', label: 'Documents tab', scoped: false }],
            },
            {
              id: 'documents',
              label: 'Documents',
              items: [{ key: 'rename', label: 'Rename', scoped: true }],
            },
          ],
        },
      ],
    });
  });

  it('loads default permission groups', async () => {
    render(
      <MemoryRouter>
        <AdminDataroomPermissionsPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Dataroom permission groups')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText('Viewer').length).toBeGreaterThan(0);
      expect(screen.getByLabelText('Documents tab')).toBeChecked();
    });
  });
});
