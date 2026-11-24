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
