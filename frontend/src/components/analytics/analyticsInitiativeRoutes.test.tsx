import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AnalyticsPage } from './AnalyticsPage';

const apiMock = vi.hoisted(() => ({ getBoard: vi.fn() }));
vi.mock('@/services/api', () => ({ useDashboardApi: () => apiMock }));
vi.mock('./OverviewDashboard', () => ({ OverviewDashboard: () => <div data-testid="overview-route" /> }));
vi.mock('./EntityDetail', () => ({ EntityDetail: () => <div data-testid="entity-route" /> }));
vi.mock('./BoardDashboard', () => ({
  BoardDashboard: ({ boardId, from, to }: { boardId: string; from: string; to: string }) => (
    <div data-testid="board-dashboard-route">{[boardId, from, to].join('|')}</div>
  ),
}));

const board = '/analytics/boards/board-1';
const period = 'from=2026-06-01&to=2026-06-30';

describe('Analytics navigation', () => {
  beforeEach(() => {
    apiMock.getBoard.mockReset().mockResolvedValue({ name: 'Board 1' });
    window.history.replaceState({}, '', '/analytics');
  });

  it.each([
    'canonical-coverage',
    'canonical-coverage/specs/spec-1',
    'flow-health',
    'flow-health/settings',
    'delivery-intelligence',
    'kg-effectiveness',
  ])('sends an old %s bookmark to its Board with the selected dates', async route => {
    window.history.replaceState({}, '', `${board}/${route}?${period}&search=legacy&owner=legacy`);
    render(<AnalyticsPage />);

    expect(await screen.findByTestId('board-dashboard-route')).toHaveTextContent('board-1|2026-06-01|2026-06-30');
    expect(window.location.pathname).toBe(board);
    expect(window.location.search).toBe(`?${period}`);
  });

  it('returns to Board Analytics when browser history reaches a retired route', async () => {
    render(<AnalyticsPage />);
    expect(screen.getByTestId('overview-route')).toBeInTheDocument();
    act(() => {
      window.history.pushState({}, '', `${board}/flow-health/settings?${period}&owner=legacy`);
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    expect(await screen.findByTestId('board-dashboard-route')).toBeInTheDocument();
    expect(window.location.pathname).toBe(board);
  });

  it('opens copied Sprint analytics links at their Board', async () => {
    window.history.replaceState({}, '', `${board}/entities/sprint/legacy?${period}`);
    render(<AnalyticsPage />);
    expect(await screen.findByTestId('board-dashboard-route')).toHaveTextContent('board-1|2026-06-01|2026-06-30');
    expect(screen.queryByTestId('entity-route')).not.toBeInTheDocument();
  });

  it('uses the overview for an invalid Board path', async () => {
    window.history.replaceState({}, '', '/analytics/boards/%/entities/spec/id');
    render(<AnalyticsPage />);
    expect(await screen.findByTestId('overview-route')).toBeInTheDocument();
    expect(apiMock.getBoard).not.toHaveBeenCalled();
  });
});
