import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import {
  GuidedHelpProvider,
  guidedHelpRegistry,
} from '@/components/guided-help';
import { HelpPanel } from '../HelpPanel';

describe('HelpPanel Requirement lint guide', () => {
  it('deep-links to the advisory score and currentness guidance', () => {
    render(
      <GuidedHelpProvider registry={guidedHelpRegistry} surface="help">
        <HelpPanel
          initialSectionId="requirement-lint"
          onClose={vi.fn()}
        />
      </GuidedHelpProvider>,
    );

    const heading = screen.getByRole('heading', {
      name: 'Requirement lint — Edition-based advisory findings',
    });
    expect(heading).toBeInTheDocument();
    expect(heading.parentElement).toHaveTextContent(/Pulse runs requirement lint automatically/i);
    expect(heading.parentElement).toHaveTextContent(/Finding count and severity are advisory/i);
    expect(heading.parentElement).toHaveTextContent(/Check pending work/i);
  });
});
