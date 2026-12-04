import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { ScopeProgress } from '@/types/scope-progress';
import { ScopeProgressPanel } from '../ScopeProgressPanel';
import { READINESS_CHANGED } from '@/lib/readinessEvents';

const api = vi.hoisted(() => ({ getScopeProgress: vi.fn(), reportTaskProgress: vi.fn() }));
vi.mock('@/services/api', () => ({ useDashboardApi: () => api }));
afterEach(cleanup);

it('keeps confirmed progress during refresh and on a temporary failure', async () => {
  const metric = { completed: 1, total: 2, percent: 50 };
  const response: ScopeProgress = {
    board_id: 'b', spec_id: 's', card_id: 'c', revision: 4, spec_revision: 2, lifecycle: 'in_progress',
    implementation: metric, validation: metric, blocking_count: 0, snapshot_id: 'first', items: [], next_cursor: null,
  };
  api.getScopeProgress.mockResolvedValueOnce(response)
    .mockRejectedValueOnce(new TypeError('Temporary network failure'))
    .mockResolvedValueOnce({ ...response, revision: 5, implementation: { completed: 2, total: 2, percent: 100 } });
  render(<ScopeProgressPanel boardId="b" specId="s" cardId="c" />);
  const ring = await screen.findByRole('progressbar', { name: 'Reported implementation' });
  fireEvent(window, new Event(READINESS_CHANGED));
  expect(ring).toHaveValue(50);
  expect(await screen.findByText('Showing the last confirmed progress. Refresh to check for updates.')).toBeVisible();
  expect(ring).toHaveValue(50);
  fireEvent.click(screen.getByRole('button', { name: 'Refresh progress' }));
  await waitFor(() => expect(ring).toHaveValue(100));
});

it('refreshes the same requirement row after a criterion is reported in Delivery', async () => {
  const awaiting: ScopeProgress = {
    board_id: 'b', spec_id: 's', card_id: 'c', revision: 4, spec_revision: 2, lifecycle: 'in_progress',
    implementation: { completed: 0, total: 1, percent: 0 }, validation: { completed: 0, total: 1, percent: 0 },
    blocking_count: 0, snapshot_id: 'before', next_cursor: null,
    items: [{ kind: 'criterion', id: 'ac', label: 'Save changes', status: 'pending', blocking: false, reason: null }],
    requirement_progress: { truncated: false, items: [{
      ref: 'fr:save', label: 'Persist changes', criterion_ids: ['ac'], scenario_ids: ['scenario'],
      implementation: 'pending', verification: 'waiting', next_step: null,
    }] },
  };
  const reported: ScopeProgress = {
    ...awaiting, revision: 5, snapshot_id: 'after',
    implementation: { completed: 1, total: 1, percent: 100 },
    items: [{ ...awaiting.items[0], status: 'done' }],
    requirement_progress: { truncated: false, items: [{
      ...awaiting.requirement_progress!.items[0], implementation: 'reported', verification: 'pending',
    }] },
  };
  api.getScopeProgress.mockResolvedValueOnce(awaiting).mockResolvedValue(reported);
  api.reportTaskProgress.mockResolvedValue({});
  render(<ScopeProgressPanel boardId="b" specId="s" cardId="c" showRequirements canRecord />);

  fireEvent.click(await screen.findByRole('button', { name: 'Record progress' }));
  const form = screen.getByRole('form', { name: 'Task progress update' });
  fireEvent.change(within(form).getByLabelText('What changed?'), { target: { value: 'Saved changes' } });
  fireEvent.change(within(form).getByLabelText('What remains?'), { target: { value: 'Run the save scenario' } });
  fireEvent.change(within(form).getByRole('combobox', { name: 'Save changes' }), { target: { value: 'done' } });
  fireEvent.click(within(form).getByRole('button', { name: 'Save progress' }));

  await waitFor(() => expect(api.reportTaskProgress).toHaveBeenCalledWith('b', 'c', expect.objectContaining({
    request_id: expect.any(String), expected_revision: 4, expected_spec_revision: 2,
    criterion_results: [{ criterion_id: 'ac', status: 'done' }],
  })));
  expect(await screen.findByText('Implemented · reported')).toHaveClass('bg-emerald-50');
  expect(screen.getByText('Awaiting evidence')).toHaveClass('bg-sky-50');
});

it.each([
  { result: 'fail', enabled: true, severity: 'blocking', label: 'Blocked', status: 'Enabled', check: 'Required',
    reason: 'Current scope has blocking progress items.' },
  { result: 'pass', enabled: true, severity: 'blocking', label: 'Passed', status: 'Enabled', check: 'Required',
    reason: 'Current scope satisfies the configured progress requirements.' },
  { result: 'skipped', enabled: false, severity: 'advisory', label: 'Skipped', status: 'Disabled', check: 'Advisory',
    reason: 'Progress is advisory for this scope.' },
] as const)('shows a $label scope gate and its effective configuration', async row => {
  const metric = { completed: 0, total: 0, percent: 'unknown' } as const;
  const response: ScopeProgress = {
    board_id: 'b', spec_id: 's', card_id: 'c', revision: 4, spec_revision: 2, lifecycle: 'in_progress',
    implementation: metric, validation: metric, blocking_count: row.result === 'fail' ? 1 : 0,
    completion_gate: {
      id: 'card.done.scope_progress', origin: 'lite_scope_progress', enabled: row.enabled, severity: row.severity,
      configuration: { implementation_results_required: false, criterion_links_required: false, scenario_results_required: row.enabled },
      scope: { type: 'task', id: 'c' }, revision: 4, result: row.result, evaluation_reason: row.reason,
    },
    snapshot_id: 'snapshot', items: [], next_cursor: null,
  };
  api.getScopeProgress.mockResolvedValue(response);
  render(<ScopeProgressPanel boardId="b" specId="s" cardId="c" />);

  fireEvent.click(await screen.findByText(row.label));
  expect(screen.getByText(row.reason)).toBeVisible();
  expect(screen.getByText(`${row.status} · ${row.severity}`)).toBeVisible();
  expect(screen.getByText('card.done.scope_progress')).toBeVisible();
  expect(screen.getByText('lite_scope_progress')).toBeVisible();
  expect(screen.getByText('task c · Revision 4')).toBeVisible();
  expect(screen.getByText('Scenario results').nextElementSibling).toHaveTextContent(row.check);
});

it('keeps focus in the panel when navigating between progress pages', async () => {
  const metric = { completed: 0, total: 0, percent: 'unknown' } as const;
  const first: ScopeProgress = {
    board_id: 'b', spec_id: 's', card_id: 'c', revision: 4, spec_revision: 2, lifecycle: 'in_progress',
    implementation: metric, validation: metric, blocking_count: 0,
    snapshot_id: 'snapshot', items: [], next_cursor: 'page-two',
  };
  api.getScopeProgress
    .mockResolvedValueOnce(first)
    .mockResolvedValueOnce({ ...first, next_cursor: null })
    .mockResolvedValueOnce(first);
  render(<ScopeProgressPanel boardId="b" specId="s" cardId="c" />);
  const heading = screen.getByRole('heading', { name: 'Recorded progress' });

  const next = await screen.findByRole('button', { name: 'Next items' });
  next.focus();
  fireEvent.click(next);
  expect(heading).toHaveFocus();
  expect(screen.getByRole('status')).toHaveTextContent('Loading progress');

  const back = await screen.findByRole('button', { name: 'First items' });
  expect(heading).toHaveFocus();
  back.focus();
  fireEvent.click(back);
  expect(heading).toHaveFocus();
  await screen.findByRole('button', { name: 'Next items' });
  expect(heading).toHaveFocus();
});

it('shows recoverable work and distinguishes a reported pass from accepted evidence', async () => {
  const passed = { completed: 1, total: 1, percent: 100 } as const;
  const response: ScopeProgress = {
    board_id: 'b', spec_id: 's', card_id: 'c', revision: 5, spec_revision: 2, lifecycle: 'in_progress',
    implementation: passed, validation: passed, verified: { completed: 0, total: 1, percent: 0 },
    blocking_count: 1, snapshot_id: 'current', next_cursor: null,
    items: [{ kind: 'scenario', id: 'scenario', label: 'Save the item', status: 'passed',
      reported_status: 'passed', reported_by: 'agent', blocking: true, reason: 'Run the scenario with proof.' }],
    latest_completion_report: {
      source: 'move_to_done', author_id: 'agent', completeness: 100, completeness_justification: 'All planned criteria met.',
      drift: 0, drift_justification: 'The implementation followed the plan.',
    },
    latest_checkpoint: {
      summary: 'Added server-side validation', remaining: 'Run the save scenario', actor_id: 'agent',
      created_at: '2026-01-20T10:00:00Z',
      source_state: { workspace_state: 'dirty', recoverability: 'external_workspace' },
      progress: { impact_delta: { files: [{ repo: 'community', path: 'src/save.py', note: 'Validate the name' }] } },
    },
  };
  api.getScopeProgress.mockResolvedValue(response);
  render(<ScopeProgressPanel boardId="b" specId="s" cardId="c" />);

  expect(await screen.findByText('Added server-side validation')).toBeVisible();
  expect(screen.getByText('src/save.py')).toBeVisible();
  expect(screen.getByText('Completeness · 100%')).toBeVisible();
  expect(screen.getByText('Drift · 0%')).toBeVisible();
  for (const name of ['Reported implementation', 'Scenario outcomes']) {
    const ring = screen.getByRole('progressbar', { name });
    expect(within(ring).getByText('100%')).toBeVisible();
    expect(ring.style.getPropertyValue('--progress-hue')).toBe('150');
  }
  const proofRing = screen.getByRole('progressbar', { name: 'Accepted scenario evidence' });
  expect(proofRing).toHaveValue(0);
  expect(within(proofRing).getByText('0%')).toBeVisible();
  expect(proofRing.style.getPropertyValue('--progress-hue')).toBe('0');
  fireEvent.click(screen.getByText('Criteria and scenarios'));
  expect(screen.getByText('Reported Passed by agent')).toBeVisible();
  expect(screen.getByText('No accepted evidence')).toBeVisible();
  expect(screen.getByText('Run the scenario with proof.')).toBeVisible();
});
