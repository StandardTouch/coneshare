import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { I18nextProvider } from 'react-i18next';
import i18n from '../../../i18n';

import { CreateRequestDialog } from '../../../components/esign/CreateRequestDialog';
import SignatureRequestsPage from '../../../pages/SignatureRequestsPage';
import * as esign from '../../../services/esign';

vi.mock('../../../services/esign', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    createSignatureRequest: vi.fn(),
    getSignatureRequest: vi.fn(),
    updateSignatureFields: vi.fn(),
    sendSignatureRequest: vi.fn(),
    listSignatureRequests: vi.fn(),
  };
});

// Stand-in for the placement editor: one button that saves a placed signature field.
vi.mock('../../../components/esign/FieldPlacementEditor', () => ({
  FieldPlacementEditor: ({ onSave }) => (
    <button
      type="button"
      onClick={() =>
        onSave([
          {
            signer_id: 'signer-1',
            field_type: 'signature',
            page_number: 1,
            x: 10,
            y: 10,
            width: 20,
            height: 5,
            required: true,
          },
        ])
      }
    >
      Save & Send
    </button>
  ),
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

const SIGNER_ULID = '01JBEEF00000000000000000001';
const REQUEST_ULID = '01JBEEF00000000000000000099';

function Harness() {
  return (
    <I18nextProvider i18n={i18n}>
      <MemoryRouter initialEntries={['/documents/doc-1']}>
        <Routes>
          <Route
            path="/documents/:documentId"
            element={
              <CreateRequestDialog
                isOpen
                onOpenChange={vi.fn()}
                document={{ id: 'doc-1', name: 'Contract.pdf' }}
                users={[{ id: SIGNER_ULID, name: 'Alice', email: 'alice@example.com' }]}
              />
            }
          />
          <Route path="/signatures" element={<SignatureRequestsPage />} />
        </Routes>
      </MemoryRouter>
    </I18nextProvider>
  );
}

async function createAndSend() {
  fireEvent.click(screen.getByRole('button', { name: /add signer/i }));
  const signerSelect = screen.getAllByRole('combobox')[0];
  fireEvent.change(signerSelect, { target: { value: SIGNER_ULID } });
  fireEvent.click(screen.getByRole('button', { name: /^next$/i }));
  const saveButton = await screen.findByRole('button', { name: /save & send/i });
  fireEvent.click(saveButton);
}

describe('CreateRequestDialog send -> /signatures', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    esign.createSignatureRequest.mockResolvedValue({ id: REQUEST_ULID });
    esign.getSignatureRequest.mockResolvedValue({
      id: REQUEST_ULID,
      signers: [{ id: 'signer-1', user: { id: SIGNER_ULID, email: 'alice@example.com' }, signing_order: 1 }],
    });
    esign.updateSignatureFields.mockResolvedValue({});
    esign.sendSignatureRequest.mockResolvedValue({});
  });

  it('renders the signatures list on first navigation after sending a request', async () => {
    esign.listSignatureRequests.mockResolvedValue([
      {
        id: REQUEST_ULID,
        title: 'Sign Contract.pdf',
        status: 'sent',
        document: { id: 'doc-1', name: 'Contract.pdf' },
        signers_count: 1,
        signed_count: 0,
        created_at: new Date().toISOString(),
      },
    ]);

    render(<Harness />);
    await createAndSend();

    await waitFor(() => {
      expect(esign.sendSignatureRequest).toHaveBeenCalledWith(REQUEST_ULID);
    });
    expect(await screen.findByText('Sign Contract.pdf')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /e-signatures/i })).toBeInTheDocument();
    expect(esign.listSignatureRequests).toHaveBeenCalledWith('created');
  });

  it('renders the empty state on /signatures when the sent list is empty', async () => {
    esign.listSignatureRequests.mockResolvedValue([]);

    render(<Harness />);
    await createAndSend();

    expect(await screen.findByRole('heading', { name: /e-signatures/i })).toBeInTheDocument();
    await waitFor(() => {
      expect(esign.listSignatureRequests).toHaveBeenCalledWith('created');
    });
  });

  it('still shows the signatures page when loading the list fails', async () => {
    esign.listSignatureRequests.mockRejectedValue(new Error('network down'));

    render(<Harness />);
    await createAndSend();

    expect(await screen.findByRole('heading', { name: /e-signatures/i })).toBeInTheDocument();
  });
});
