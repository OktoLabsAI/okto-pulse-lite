import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { ScopeProgress } from '@/types/scope-progress';
import { ScopeProgressPanel } from '../ScopeProgressPanel';

const api = vi.hoisted(() => ({ getScopeProgress: vi.fn() }));
vi.mock('@/services/api', () => ({ useDashboardApi: () => api }));
afterEach(cleanup);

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
  expect(screen.getByRole('progressbar', { name: 'Accepted scenario evidence' })).toHaveValue(0);
  fireEvent.click(screen.getByText('Criteria and scenarios'));
  expect(screen.getByText('Reported Passed by agent')).toBeVisible();
  expect(screen.getByText('No accepted evidence')).toBeVisible();
  expect(screen.getByText('Run the scenario with proof.')).toBeVisible();
});
