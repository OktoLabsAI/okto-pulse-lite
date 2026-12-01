import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { ContextSelector } from '../ContextSelector';

describe('ContextSelector keyboard navigation', () => {
  it.each([false, true])('keeps the keyboard inside the selector (knowledgeOnly=%s)', async (knowledgeOnly) => {
    const onConfirm = vi.fn();
    function Fixture() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>Open selector</button>
          {open && (
            <ContextSelector
              title="Current discovery"
              targetLabel={knowledgeOnly ? 'Spec Draft' : 'Refinement'}
              description="Choose the context to carry over."
              items={[]}
              knowledgeOnly={knowledgeOnly}
              onCancel={() => setOpen(false)}
              onConfirm={onConfirm}
            />
          )}
          <button type="button">Other action</button>
        </>
      );
    }
    render(<Fixture />);
    const opener = screen.getByRole('button', { name: 'Open selector' });
    opener.focus();
    fireEvent.click(opener);
    const dialog = screen.getByRole('dialog', { name: knowledgeOnly ? 'Create Spec Draft' : 'Create Refinement' });
    const cancel = screen.getByRole('button', { name: /^Cancel$/ });
    const initial = knowledgeOnly ? cancel : screen.getByRole('textbox');
    await waitFor(() => expect(initial).toHaveFocus());
    const confirm = screen.getByRole('button', { name: /create /i });
    if (!knowledgeOnly) {
      expect(initial).toHaveAccessibleName('Refinement Title');
      expect(confirm).toBeDisabled();
    }
    const last = knowledgeOnly ? confirm : cancel;
    fireEvent.keyDown(initial, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(initial).toHaveFocus();
    fireEvent.keyDown(initial, { key: 'Escape' });
    expect(dialog).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
    expect(onConfirm).not.toHaveBeenCalled();
  });
});
