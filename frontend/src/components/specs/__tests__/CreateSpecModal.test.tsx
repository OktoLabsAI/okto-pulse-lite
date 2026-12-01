import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { CreateSpecModal } from '../CreateSpecModal';

const api = vi.hoisted(() => ({ createSpec: vi.fn() }));
vi.mock('@/services/api', () => ({ useDashboardApi: () => api }));
vi.mock('react-hot-toast', () => ({ default: { success: vi.fn(), error: vi.fn() } }));

describe('CreateSpecModal current requirement contract', () => {
  beforeEach(() => { vi.clearAllMocks(); api.createSpec.mockResolvedValue({ id: 'spec-created' }); });

  it('authors FR/TR/AC as objects and sends the selected delivery context', async () => {
    const created = vi.fn();
    render(<CreateSpecModal boardId="board" onClose={vi.fn()} onCreated={created} />);
    fireEvent.change(screen.getByPlaceholderText('What needs to be built?'), { target: { value: 'New Spec' } });
    fireEvent.change(screen.getByLabelText('Delivery context *'), { target: { value: 'greenfield' } });
    for (const [placeholder, value] of [
      [/functional requirement/i, 'FR text'],
      [/technical constraint/i, 'TR text'],
      [/acceptance criteri/i, 'AC text'],
    ] as const) {
      const input = screen.getByPlaceholderText(placeholder);
      fireEvent.change(input, { target: { value } });
      fireEvent.keyDown(input, { key: 'Enter' });
    }
    fireEvent.submit(screen.getByPlaceholderText('What needs to be built?').closest('form')!);
    await waitFor(() => expect(created).toHaveBeenCalledWith({ id: 'spec-created' }));
    expect(api.createSpec).toHaveBeenCalledWith('board', expect.objectContaining({
      title: 'New Spec', delivery_context: 'greenfield',
      functional_requirements: [{ text: 'FR text' }],
      technical_requirements: [{ text: 'TR text' }],
      acceptance_criteria: [{ text: 'AC text' }],
    }));
  });

  it('requires delivery context without inventing a default', () => {
    render(<CreateSpecModal boardId="board" onClose={vi.fn()} onCreated={vi.fn()} />);
    const title = screen.getByPlaceholderText('What needs to be built?');
    fireEvent.change(title, { target: { value: 'New Spec' } });
    fireEvent.submit(title.closest('form')!);
    expect(api.createSpec).not.toHaveBeenCalled();
  });

  it('restores focus after removing a draft requirement and dismissing the form', async () => {
    function FormHarness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>Open Spec form</button>
          {open && <CreateSpecModal boardId="board" onClose={() => setOpen(false)} onCreated={vi.fn()} />}
        </>
      );
    }

    render(<FormHarness />);
    const opener = screen.getByRole('button', { name: 'Open Spec form' });
    opener.focus();
    fireEvent.click(opener);
    const dialog = screen.getByRole('dialog', { name: 'New Spec' });
    await waitFor(() => expect(within(dialog).getByRole('textbox', { name: /^Title/ })).toHaveFocus());

    const draft = within(dialog).getByRole('textbox', { name: 'Functional Requirements' });
    draft.focus();
    fireEvent.change(draft, { target: { value: 'Retain the input' } });
    fireEvent.keyDown(draft, { key: 'Enter' });
    const remove = within(dialog).getByRole('button', { name: 'Remove Retain the input' });
    remove.focus();
    fireEvent.click(remove);
    expect(remove).not.toBeInTheDocument();
    expect(draft).toHaveFocus();

    fireEvent.keyDown(draft, { key: 'Escape' });
    expect(dialog).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
    expect(api.createSpec).not.toHaveBeenCalled();
  });
});
