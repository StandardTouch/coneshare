import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import { AdminUserAccessReportPage } from '../../pages/AdminUserAccessReportPage';
import * as api from '../../services/api';
import '../../i18n';

vi.mock('../../services/api', () => ({
  getAdminUserAccessReport: vi.fn(),
  exportAdminUserAccessReportCsv: vi.fn(),
}));

const sampleRow = {
  user_id: 'user-1',
  name: 'Alice',
  email: 'alice@example.com',
  dataroom_id: 'dr-1',
  dataroom_name: 'Main room',
  roles: [{ id: 'r1', name: 'Member', slug: 'member', scope: 'all_datarooms' }],
  effective_summary: { view: true, download: false, upload: false, delete: false, share: false },
  permission_labels: ['View files', 'View dataroom'],
};

describe('AdminUserAccessReportPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.getAdminUserAccessReport.mockResolvedValue({
      data: { results: [sampleRow], count: 1 },
    });
    api.exportAdminUserAccessReportCsv.mockResolvedValue({ data: new Blob(['csv']) });
    window.URL.createObjectURL = vi.fn(() => 'blob:mock');
    window.URL.revokeObjectURL = vi.fn();
  });

  it('renders the report table without throwing', async () => {
    render(
      <MemoryRouter>
        <AdminUserAccessReportPage />
      </MemoryRouter>
    );

    expect(await screen.findByRole('heading', { name: /user access report/i })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Alice')).toBeInTheDocument();
      expect(screen.getByText('Main room')).toBeInTheDocument();
    });
  });

  it('expands permission details when Details is clicked', async () => {
    render(
      <MemoryRouter>
        <AdminUserAccessReportPage />
      </MemoryRouter>
    );

    await screen.findByText('Alice');
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));

    expect(await screen.findByText('View files')).toBeInTheDocument();
    expect(screen.getByText('View dataroom')).toBeInTheDocument();
  });

  it('requests CSV export with current filters', async () => {
    render(
      <MemoryRouter>
        <AdminUserAccessReportPage />
      </MemoryRouter>
    );

    await screen.findByText('Alice');
    fireEvent.change(screen.getByPlaceholderText('Filter by user'), {
      target: { value: 'alice' },
    });
    await waitFor(() => {
      expect(api.getAdminUserAccessReport).toHaveBeenLastCalledWith(
        expect.objectContaining({ user: 'alice' })
      );
    });

    fireEvent.click(screen.getByRole('button', { name: /export csv/i }));

    await waitFor(() => {
      expect(api.exportAdminUserAccessReportCsv).toHaveBeenCalledWith(
        expect.objectContaining({ user: 'alice' })
      );
    });
  });
});