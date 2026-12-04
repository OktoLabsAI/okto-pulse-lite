import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import {
  GuidedHelpProvider,
  guidedHelpRegistry,
} from '@/components/guided-help';
import { HelpPanel } from '../HelpPanel';

describe('HelpPanel ambiguity assessment lifecycle guidance', () => {
  it('explains when Ideation and Refinement assessments can be recorded', () => {
    render(
      <GuidedHelpProvider registry={guidedHelpRegistry} surface="help">
        <HelpPanel initialSectionId="ideations" onClose={vi.fn()} />
      </GuidedHelpProvider>,
    );

    let heading = screen.getByRole('heading', {
      name: 'Ideation evaluation',
    });
    expect(heading.parentElement).toHaveTextContent(
      /In Evaluate, record Domains, Dependencies, and Ambiguity together/i,
    );
    expect(heading.parentElement).toHaveTextContent(
      /Other lifecycle states show the recorded results/i,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Refinements' }));

    heading = screen.getByRole('heading', {
      name: 'Ambiguity assessment lifecycle',
    });
    expect(heading.parentElement).toHaveTextContent(
      /Record an ambiguity assessment in Evaluate/i,
    );
    expect(heading.parentElement).toHaveTextContent(
      /findings remain available regardless of the gate setting/i,
    );
  });
});
