import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import {
  GuidedHelpProvider,
  guidedHelpRegistry,
} from '@/components/guided-help';
import { HelpPanel } from '../HelpPanel';

describe('HelpPanel Resource Gate authority', () => {
  it('documents optional project resources', () => {
    render(
      <GuidedHelpProvider registry={guidedHelpRegistry} surface="help">
        <HelpPanel onClose={vi.fn()} />
      </GuidedHelpProvider>,
    );

    fireEvent.click(
      screen.getByRole('button', { name: /Governance & rules/i }),
    );

    const dialog = screen.getByRole('dialog', { name: 'Help Guide' });
    expect(screen.getByRole('heading', { name: 'Optional project resources' })).toBeInTheDocument();
    expect(dialog).toHaveTextContent(/Architecture diagrams, mockups, Knowledge Base entries and attachments are optional/i);
    expect(dialog).toHaveTextContent(/Attach them when they clarify the work/i);
  });
});
