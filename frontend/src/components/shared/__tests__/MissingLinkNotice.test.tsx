import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MissingLinkNotice } from '../MissingLinkNotice';
import type { MissingLinkContext } from '@/types';

const context: MissingLinkContext = {
  status: 'available', mode: 'blocking', authority: 'relational_source', would_block_done: true,
  finding_count: 1, truncated: false, findings: [{ source_ref: 'spec:s:decisions:d',
    field: 'linked_requirements', target_ref: 'fr-1', reason: 'target_absent',
    correction_operation: 'update_spec_entity' }],
};
const scope = { type: 'spec', id: 's', revision: 7 } as const;

describe('MissingLinkNotice', () => {
  it('shows the exact references and keeps the gate visible through policy and finding changes', () => {
    const { rerender } = render(<MissingLinkNotice context={context} scope={scope} />);
    expect(screen.getByText('Reference gate · Blocked')).toBeVisible();
    expect(screen.getByText('Reference: fr-1')).toBeInTheDocument();
    expect(screen.getByText('Correct these references before completion.')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Gate details'));
    expect(screen.getByText('spec.done.missing_link_gate')).toBeVisible();
    expect(screen.getByText('relational_source')).toBeVisible();
    expect(screen.getByText('spec s · Revision 7')).toBeVisible();
    expect(screen.getByText('Enabled · Blocking')).toBeVisible();

    rerender(<MissingLinkNotice context={{ ...context, mode: 'advisory', would_block_done: false }} scope={scope} />);
    expect(screen.getByText('Reference gate · Skipped')).toBeVisible();
    expect(screen.getByText('Disabled · Advisory')).toBeVisible();
    expect(screen.getByText('Advisory: these references do not block completion.')).toBeInTheDocument();

    const corrected = { ...context, finding_count: 0, findings: [], would_block_done: false };
    rerender(<MissingLinkNotice context={corrected} scope={scope} />);
    expect(screen.getByText('Reference gate · Passed')).toBeVisible();
    expect(screen.getByText('Current declared references are resolved.')).toBeVisible();
    expect(screen.queryByText('Reference: fr-1')).not.toBeInTheDocument();
    rerender(<MissingLinkNotice context={{ ...corrected, mode: 'advisory' }} scope={scope} />);
    expect(screen.getByText('Reference gate · Skipped')).toBeVisible();
  });
  it('does not mistake unavailability for zero or expose denied details', () => {
    const unavailable: MissingLinkContext = { ...context, status: 'unavailable', findings: [], finding_count: null };
    const { rerender } = render(<MissingLinkNotice context={unavailable} scope={scope} />);
    expect(screen.getByRole('status')).toHaveTextContent('Completion requires a successful check');
    expect(screen.getByText('Reference gate · Blocked')).toBeVisible();
    expect(screen.queryByText('Reference: fr-1')).not.toBeInTheDocument();
    rerender(<MissingLinkNotice context={{ ...unavailable, mode: null, would_block_done: null }} scope={scope} />);
    expect(screen.getByRole('status')).toHaveTextContent('Current reference checks are unavailable.');
    expect(screen.queryByText('Reference gate · Passed')).not.toBeInTheDocument();
    rerender(<MissingLinkNotice context={{ ...context, status: 'not_authorized' }} scope={scope} />);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Missing reference checks' })).not.toBeInTheDocument();
    expect(screen.queryByText('Reference: fr-1')).not.toBeInTheDocument();
  });
  it('preserves the full count when details are bounded', () => {
    render(<MissingLinkNotice context={{ ...context, finding_count: 100, truncated: true }} scope={scope} />);
    expect(screen.getByText('100 unresolved declared reference(s)')).toBeInTheDocument();
    expect(screen.getByText(/Showing a bounded selection/)).toBeInTheDocument();
  });
});
