import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { useDialogFocusTrap } from '../useDialogFocusTrap';

function TrappedDialog({ children }: { children?: ReactNode }) {
  const trap = useDialogFocusTrap(true, '[data-initial]');
  return (
    <div
      ref={trap.dialogRef}
      role="dialog"
      tabIndex={-1}
      onKeyDown={trap.onKeyDown}
    >
      <div style={{ display: 'none' }}><button type="button">Hidden before first</button></div>
      <button type="button" data-initial>First</button>
      <button type="button">Last</button>
      {children}
      <div hidden><button type="button">Hidden after last</button></div>
    </div>
  );
}

describe('useDialogFocusTrap', () => {
  it('includes a native disclosure in Tab wrapping and skips its collapsed content', async () => {
    const { rerender } = render(
      <TrappedDialog>
        <details>
          <summary>Source path</summary>
          <button type="button">Continue from source</button>
        </details>
      </TrappedDialog>,
    );
    const first = screen.getByRole('button', { name: 'First' });
    const lastButton = screen.getByRole('button', { name: 'Last' });
    const disclosure = screen.getByText('Source path');
    await waitFor(() => expect(first).toHaveFocus());
    lastButton.focus();
    expect(fireEvent.keyDown(lastButton, { key: 'Tab' })).toBe(true);
    first.focus();
    fireEvent.keyDown(first, { key: 'Tab', shiftKey: true });
    expect(disclosure).toHaveFocus();
    fireEvent.keyDown(disclosure, { key: 'Tab' });
    expect(first).toHaveFocus();

    rerender(
      <TrappedDialog>
        <details open>
          <summary>Source path</summary>
          <button type="button">Continue from source</button>
        </details>
      </TrappedDialog>,
    );
    fireEvent.keyDown(first, { key: 'Tab', shiftKey: true });
    expect(screen.getByRole('button', { name: 'Continue from source' })).toHaveFocus();
  });

  it('preserves focus deliberately set inside the dialog before the initial frame', async () => {
    render(<TrappedDialog />);
    const last = screen.getByRole('button', { name: 'Last' });
    last.focus();
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
    expect(last).toHaveFocus();
  });

  it('sets initial focus, wraps Tab in both directions, and restores the opener', async () => {
    const opener = document.createElement('button');
    document.body.appendChild(opener);
    opener.focus();
    const { unmount } = render(<TrappedDialog />);
    const dialog = screen.getByRole('dialog');
    const first = screen.getByRole('button', { name: 'First' });
    const last = screen.getByRole('button', { name: 'Last' });

    await waitFor(() => expect(first).toHaveFocus());
    last.focus();
    fireEvent.keyDown(dialog, { key: 'Tab' });
    expect(first).toHaveFocus();
    first.focus();
    fireEvent.keyDown(dialog, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();

    dialog.focus();
    fireEvent.keyDown(dialog, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();

    unmount();
    expect(opener).toHaveFocus();
    opener.remove();
  });
});
