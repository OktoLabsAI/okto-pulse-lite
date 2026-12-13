import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { SpecCoveragePanel } from '../SpecCoveragePanel';
import type { SpecCoverageResponse } from '../specCoverageTypes';
import { persistedProjection } from '@/components/code-traceability/__tests__/readinessFixture';
import { deliverySummary } from '@/components/code-traceability/__tests__/deliverySummaryFixture';
import { READINESS_CHANGED } from '@/lib/readinessEvents';

const api = vi.hoisted(() => ({
  activateBoardRuntime: vi.fn(), getSpecCoverage: vi.fn(),
  getScopeProgress: vi.fn(),
  getPersistedReadinessProjection: vi.fn(),
  getDeliverySummary: vi.fn(),
}));
vi.mock('@/services/api', () => ({ useDashboardApi: () => api }));
vi.mock('@/components/code-traceability/DeliveryEvidencePanel', () => ({
  DeliveryEvidenceDetails: () => <div>Persisted coverage table</div>,
}));

function sourceCoverage(): SpecCoverageResponse {
  return {
    view: 'coverage', subject_ref: 'spec:s', edition: 1, authority: 'informational',
    data_source: 'relational',
    projection_freshness: { state: 'unknown', graph_generation: null,
      source_checkpoint: 'source', projection_checkpoint: null, checked_at: '2026-10-25T00:00:00Z' },
    completeness: { complete_for_scope: false, truncated: false, limitations: [] },
    structure: { authority: 'spec_coverage_summary', interpretation: 'planning_links_not_delivery_proof',
      complete_for_scope: false, summary: null,
      graph: { state: 'unavailable', complete_for_scope: false, expected_nodes: null,
        observed_nodes: null, missing_nodes: null, missing_relations: null } },
    // The older structural query reports zero; proof meters must use the
    // generation read shared with the Coverage by obligation table.
    delivery: { state: 'available', authority: 'evaluate_delivery_coverage',
      complete_for_scope: true, counts: { obligations: 9, implementation_proven: 0,
        verification_proven: 0, observed_obligations: 9, decisions: 0,
        decisions_verified: 0 }, blockers: [], rejected_record_refs: [], interpretation: '' },
    items: [], next_cursor: null,
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  api.getSpecCoverage.mockResolvedValue(sourceCoverage());
  api.getScopeProgress.mockImplementation((_board, _spec, options) => Promise.resolve({
    ...recordedProgress(),
    items: options.itemKind === 'criterion' ? [{ kind: 'criterion', id: 'c', label: 'Implement settings', status: 'done' }]
      : options.itemKind === 'scenario' ? [{ kind: 'scenario', id: 's1', label: 'Verify settings', status: 'passed',
        verification_status: 'passed', verification_id: 'receipt-1' }] : [],
  }));
  const value = persistedProjection();
  value.summaries[0].implementation.percent = 88;
  value.summaries[0].implementation.satisfied = 8;
  value.summaries[0].implementation.applicable = 9;
  value.summaries[0].verification.percent = 50;
  api.getPersistedReadinessProjection.mockResolvedValue(value);
  api.getDeliverySummary.mockResolvedValue(deliverySummary());
});
afterEach(cleanup);

function recordedProgress(completed = 2) {
  return {
    board_id: 'b', spec_id: 's', card_id: null, spec_revision: 1, lifecycle: 'in_progress',
    implementation: { completed, total: 3, percent: Math.floor(completed / 3 * 100) },
    validation: { completed: 2, total: 2, percent: 100 }, verified: { completed: 1, total: 2, percent: 50 },
    blocking_count: 0, items: [], next_cursor: null,
  };
}

it('updates the coverage rings and their color when work is recorded', async () => {
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1" onOpenSection={() => {}} />);
  const implementation = await screen.findByRole('progressbar', { name: 'Implementation proof' });
  const verification = await screen.findByRole('progressbar', { name: 'Verification proof' });
  expect(implementation).toHaveAttribute('aria-valuenow', '2');
  expect(verification).toHaveAttribute('aria-valuenow', '1');
  expect(implementation.querySelector('circle[pathLength]')).toHaveAttribute('stroke-dasharray', '66 100');
  expect(verification.querySelector('circle[pathLength]')).toHaveAttribute('stroke-dasharray', '50 100');
  expect(within(implementation).getByText('66%')).toBeVisible();
  expect(implementation.style.getPropertyValue('--progress-hue')).toBe('99');
  api.getScopeProgress.mockResolvedValue(recordedProgress(3));
  fireEvent(window, new Event(READINESS_CHANGED));
  await waitFor(() => expect(within(implementation).getByText('100%')).toBeVisible());
  expect(implementation.style.getPropertyValue('--progress-hue')).toBe('150');
});

it('uses the Task reports for each requirement even when repository evidence still shows missing', async () => {
  const assessment = persistedProjection();
  assessment.units = [{
    card_id: null, kind: 'obligation', ref: 'fr:settings', spec_edition: 1, semantic_sha256: 'a'.repeat(64),
    contribution_card_ids: ['task'], implementation_state: 'missing', verification_state: 'missing',
    implementation_reason_codes: [], verification_reason_codes: [],
  }];
  api.getPersistedReadinessProjection.mockResolvedValue(assessment);
  const recorded = (verification: 'pending' | 'verified') => ({
    ...recordedProgress(3), requirement_progress: { truncated: false, items: [{
      ref: 'fr:settings', label: 'Save settings', implementation: 'reported', verification,
      criterion_ids: ['criterion'], scenario_ids: ['scenario'],
      next_step: verification === 'pending' ? 'Run the linked scenario.' : null,
    }] },
  });
  api.getScopeProgress.mockImplementation((_board, _spec, options) =>
    Promise.resolve(options.includeRequirements ? recorded('pending') : recordedProgress(3)));
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1" onOpenSection={() => {}} />);
  await screen.findByRole('progressbar', { name: 'Implementation proof' });
  fireEvent.click(screen.getByRole('button', { name: 'View Implementation proof details' }));
  const row = await screen.findByRole('row', { name: /Save settings.*Implemented · reported/ });
  expect(within(row).getByText('Awaiting evidence')).toBeVisible();
  expect(within(row).getByText('Run the linked scenario.')).toBeVisible();

  api.getScopeProgress.mockImplementation((_board, _spec, options) =>
    Promise.resolve(options.includeRequirements ? recorded('verified') : recordedProgress(3)));
  fireEvent(window, new Event(READINESS_CHANGED));
  expect(await within(row).findByText('Verified')).toBeVisible();
  expect(within(row).queryByText('Run the linked scenario.')).not.toBeInTheDocument();
  expect(api.getPersistedReadinessProjection).toHaveBeenCalledOnce();
});

it('replaces the summary with each detail view and returns to the meters', async () => {
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1" onOpenSection={() => {}} />);
  await screen.findByRole('progressbar', { name: 'Verification proof' });
  const back = () => {
    fireEvent.click(screen.getByRole('button', { name: 'Back to Coverage' }));
    expect(screen.getByRole('heading', { name: 'Coverage' })).toHaveFocus();
    expect(screen.getByRole('progressbar', { name: 'Verification proof' })).toBeVisible();
  };
  fireEvent.click(screen.getByRole('button', { name: 'View Planning coverage details' }));
  expect(screen.getByRole('heading', { name: 'Planning coverage' })).toHaveFocus();
  expect(screen.queryByRole('progressbar', { name: 'Verification proof' })).not.toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Authoritative structural coverage' })).toBeVisible();
  expect(screen.queryByText('The graph details could not be loaded.')).not.toBeInTheDocument();
  const generation = await screen.findByText('Delivery generation: generation-1');
  expect(generation).not.toBeVisible();
  const diagnostics = screen.getByText('Technical diagnostics');
  fireEvent.click(diagnostics);
  expect(generation).toBeVisible();
  expect(await screen.findByText('The graph details could not be loaded.')).toBeVisible();
  back();
  expect(screen.queryByText('Technical diagnostics')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'View Implementation proof details' }));
  const implemented = screen.getByRole('region', { name: 'Implementation proof' });
  expect(await within(implemented).findByText('Implement settings')).toBeVisible();
  expect(within(implemented).getByText('Persisted coverage table')).toBeVisible();
  expect(screen.getByText('Delivery data is current')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Delivery status' })).not.toBeInTheDocument();
  back();
  fireEvent.click(screen.getByRole('button', { name: 'View Verification proof details' }));
  const verified = screen.getByRole('region', { name: 'Verification proof' });
  expect(await within(verified).findByText('Verify settings')).toBeVisible();
  expect(within(verified).getByText('Current proof')).toBeVisible();
  fireEvent.click(within(verified).getByText('Evidence reference'));
  expect(within(verified).getByText('receipt-1')).toBeVisible();
  expect(screen.queryByText('Implement settings')).not.toBeInTheDocument();
  expect(screen.queryByRole('progressbar', { name: 'Verification proof' })).not.toBeInTheDocument();
  back();
  expect(screen.queryByText('Verify settings')).not.toBeInTheDocument();
  expect(api.getSpecCoverage).toHaveBeenCalledTimes(2);
  expect(api.getPersistedReadinessProjection).toHaveBeenCalledOnce();
});

it('does not invoke the structural coverage query without planning read authority', async () => {
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1"
    canReadSummary={false} canReadImplementation onOpenSection={() => {}} />);
  fireEvent.click(screen.getByRole('button', { name: 'View Implementation proof details' }));
  expect(await screen.findByText('Persisted coverage table')).toBeVisible();
  expect(api.getSpecCoverage).not.toHaveBeenCalled();
  expect(api.getPersistedReadinessProjection).toHaveBeenCalledOnce();
});

it('shows waiting without inventing zero before the first generation', async () => {
  const value = persistedProjection();
  value.projection.freshness = 'pending_initial';
  value.projection.generation_id = null;
  value.summaries = [];
  api.getPersistedReadinessProjection.mockResolvedValue(value);
  api.getScopeProgress.mockReturnValue(new Promise(() => {}));
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1" onOpenSection={() => {}} />);
  const implementation = await screen.findByText('Implementation proof');
  expect(within(implementation.closest('div')!).getByText('Loading')).toBeVisible();
  const verification = screen.getByText('Verification proof');
  expect(within(verification.closest('div')!).getByText('Loading')).toBeVisible();
  expect(within(implementation.closest('div')!).queryByText('0%')).not.toBeInTheDocument();
});

it('shows when an implementation scope has no criteria', async () => {
  api.getScopeProgress.mockResolvedValue({
    ...recordedProgress(), implementation: { completed: 0, total: 0, percent: 'unknown' },
  });
  render(<SpecCoveragePanel boardId="b" specId="s" revision="1" onOpenSection={() => {}} />);
  const implementation = await screen.findByText('Implementation proof');
  await waitFor(() => expect(within(implementation.closest('div')!).getByText('No criteria')).toBeVisible());
});
