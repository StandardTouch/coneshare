import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { FolderAccessDialog } from '../../../components/datarooms/FolderAccessDialog';
import * as api from '../../../services/api';
import '../../../i18n';

vi.mock('../../../services/api', () => ({
  getDataroomCollaborators: vi.fn(),
  getDataroomFolderAccess: vi.fn(),
  updateDataroomFolderAccess: vi.fn(),
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

describe('FolderAccessDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getDataroomCollaborators.mockResolvedValue({
      data: {
        collaborators: [
          { user: { id: 'u2', name: 'Alex Collaborator', email: 'alex@example.com' } },
          { user: { id: 'u3', name: 'Sam Viewer', email: 'sam@example.com' } },
        ],
      },
    });
    api.getDataroomFolderAccess.mockResolvedValue({
      data: { mode: 'all', collaborators: [] },
    });
    api.updateDataroomFolderAccess.mockResolvedValue({ data: { mode: 'selected' } });
  });

  it('saves selected collaborators for a folder', async () => {
    const user = userEvent.setup();
    render(
      <FolderAccessDialog
        isOpen
        onOpenChange={vi.fn()}
        dataroomId="dr1"
        folder={{ id: 'f1', name: 'Finance', type: 'folder' }}
      />
    );

    expect(await screen.findByText('Folder access')).toBeInTheDocument();
    await user.click(screen.getByLabelText('Selected collaborators'));
    await user.click(await screen.findByLabelText('Alex Collaborator'));
    await user.click(screen.getByRole('button', { name: 'Save access' }));

    await waitFor(() => {
      expect(api.updateDataroomFolderAccess).toHaveBeenCalledWith('f1', {
        mode: 'selected',
        user_ids: ['u2'],
      });
    });
  });

  it('filters collaborators with the search box', async () => {
    const user = userEvent.setup();
    render(
      <FolderAccessDialog
        isOpen
        onOpenChange={vi.fn()}
        dataroomId="dr1"
        folder={{ id: 'f1', name: 'Finance', type: 'folder' }}
      />
    );

    await user.click(await screen.findByLabelText('Selected collaborators'));
    expect(await screen.findByText('Alex Collaborator')).toBeInTheDocument();
    expect(screen.getByText('Sam Viewer')).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText(/Search team members/i), 'sam');
    expect(screen.queryByText('Alex Collaborator')).not.toBeInTheDocument();
    expect(screen.getByText('Sam Viewer')).toBeInTheDocument();
  });
});
