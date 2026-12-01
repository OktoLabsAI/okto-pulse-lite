import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { KGHelpModal } from '../KGHelpModal';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';

describe('KGHelpModal schema contract', () => {
  afterEach(cleanup);

  it('shows the coordinated 0.7.0 graph schema version', () => {
    render(<KGHelpModal onClose={vi.fn()} />);
    expect(screen.getByText('Schema version: 0.7.0')).toBeInTheDocument();
  });

  it('keeps the graph inactive until its help dialog closes and returns focus', () => {
    const closeGraph = vi.fn();
    const refresh = vi.fn();
    function GraphWithHelp() {
      const [open, setOpen] = useState(false);
      useEscapeToClose(closeGraph);
      return (
        <div role="dialog" aria-label="Knowledge Graph" onKeyDown={refresh}>
          <button type="button" onClick={() => setOpen(true)}>Open graph help</button>
          {open && <KGHelpModal onClose={() => setOpen(false)} />}
        </div>
      );
    }
    render(<GraphWithHelp />);
    const graph = screen.getByRole('dialog', { name: /^Knowledge Graph$/ });
    const opener = within(graph).getByRole('button', { name: 'Open graph help' });
    opener.focus();
    fireEvent.click(opener);

    const help = screen.getByRole('dialog', { name: 'Knowledge Graph Help' });
    expect(graph).not.toContainElement(help);
    expect(graph.inert).toBe(true);
    expect(help).toHaveFocus();
    const topic = within(help).getByRole('combobox', { name: 'Help topic' });
    fireEvent.change(topic, { target: { value: 'node-types' } });
    expect(within(help).getByTestId('kg-help-content-node-types')).toBeInTheDocument();
    fireEvent.keyDown(topic, { key: 'r' });
    fireEvent.keyDown(topic, { key: '?' });
    expect(refresh).not.toHaveBeenCalled();

    fireEvent.keyDown(help, { key: 'Escape' });
    expect(help).not.toBeInTheDocument();
    expect(graph.inert).toBe(false);
    expect(opener).toHaveFocus();
    expect(closeGraph).not.toHaveBeenCalled();
    fireEvent.keyDown(opener, { key: 'Escape' });
    expect(closeGraph).toHaveBeenCalledOnce();
  });

  it.each(['overview', 'consolidation-process', 'how-to-explore'])(
    'keeps %s guidance free of retired planning and maintenance workflows', (section) => {
      render(<KGHelpModal onClose={vi.fn()} initialSectionId={section} />);
      const content = screen.getByTestId(`kg-help-content-${section}`);
      expect(content).not.toHaveTextContent(/sprint|historical consolidation|backfill|retry button|toggle consolidation/i);
    },
  );
});
