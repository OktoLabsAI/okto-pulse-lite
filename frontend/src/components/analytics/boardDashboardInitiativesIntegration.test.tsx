import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  getBoardAnalyticsFunnel: vi.fn(),
  getBoardAnalyticsQuality: vi.fn(),
  getBoardAnalyticsAgents: vi.fn(),
  getBoardAnalyticsValidations: vi.fn(),
  getBoardDeliveryForecast: vi.fn(),
  getBoardKgAnalytics: vi.fn(),
  getCanonicalBoardCoverage: vi.fn(),
  getBoardFlowHealth: vi.fn(),
  getSpecReadiness: vi.fn(),
  getPolicyResourceReadiness: vi.fn(),
  getBoardAnalyticsEntities: vi.fn(),
}));

vi.mock('@/services/api', () => ({ useDashboardApi: () => apiMock }));
vi.mock('recharts', () => ({
  ScatterChart: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  Scatter: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  ReferenceLine: () => null,
  ResponsiveContainer: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  Cell: () => null,
}));
import { BoardDashboard } from './BoardDashboard';

const funnel = {
  stories: 0,
  story_conversion_pct: 0,
  ideations: 0,
  ideations_done: 0,
  refinements: 0,
  specs: 0,
  specs_done: 0,
  sprints: 0,
  cards: 0,
  cards_impl: 0,
  cards_test: 0,
  cards_bug: 0,
  done: 0,
  rules_count: 0,
  contracts_count: 0,
  specs_with_rules: 0,
  specs_with_contracts: 0,
  spec_status_breakdown: {},
  sprint_status_breakdown: {},
  card_status_breakdown: {},
  bugs_total: 0,
  bugs_open: 0,
  bugs_by_severity: { critical: 0, major: 0, minor: 0 },
  avg_cycle_hours: null,
};

const validations = {
  spec_validation_gate: {
    total_submitted: 0,
    total_success: 0,
    total_failed: 0,
    success_rate: null,
    avg_attempts_per_spec: null,
    avg_scores: { completeness: null, assertiveness: null, ambiguity: null },
    rejection_reasons: { completeness_below: 0, assertiveness_below: 0, ambiguity_above: 0, reject_recommendation: 0 },
    specs_with_validation: 0,
    per_spec: [],
  },
  task_validation_gate: {
    total_submitted: 0,
    total_success: 0,
    total_failed: 0,
    success_rate: null,
    avg_attempts_per_card: null,
    first_pass_rate: null,
    avg_scores: { confidence: null, completeness: null, drift: null },
    rejection_reasons: { confidence_below: 0, completeness_below: 0, drift_above: 0, reject_recommendation: 0 },
    cards_with_validation: 0,
    per_card: [],
  },
  spec_evaluation: { total_submitted: 0, approve_rate: null, avg_overall_score: null, specs_with_evaluation: 0 },
  sprint_evaluation: { total_submitted: 0, approve_rate: null, avg_overall_score: null, sprints_with_evaluation: 0 },
};

describe('Board Analytics', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMock.getBoardAnalyticsFunnel.mockResolvedValue(funnel);
    apiMock.getBoardAnalyticsQuality.mockResolvedValue({ conclusion_reported: [], validation_reported: [] });
    apiMock.getBoardAnalyticsAgents.mockResolvedValue([]);
    apiMock.getBoardAnalyticsValidations.mockResolvedValue(validations);
    apiMock.getBoardAnalyticsEntities.mockResolvedValue({ total: 0, offset: 0, limit: 50, items: [] });
  });

  it('keeps the board metrics and removes the five panels and their requests', async () => {
    render(<BoardDashboard boardId="board-1" from="2026-07-01" to="2026-07-31" onSelectEntity={vi.fn()} />);

    expect(await screen.findByRole('heading', { name: 'Validation Gates' })).toBeInTheDocument();
    expect(screen.getByText('Recorded scope progress', { exact: true })).toBeInTheDocument();
    for (const name of ['Board KG Analytics', 'Canonical Coverage & Traceability', 'Flow Health', 'Spec & Policy Readiness', 'Delivery Intelligence']) {
      expect(screen.queryByRole('heading', { name })).not.toBeInTheDocument();
    }
    for (const read of [apiMock.getBoardKgAnalytics, apiMock.getCanonicalBoardCoverage, apiMock.getBoardFlowHealth,
      apiMock.getSpecReadiness, apiMock.getPolicyResourceReadiness, apiMock.getBoardDeliveryForecast]) {
      expect(read).not.toHaveBeenCalled();
    }
    expect(apiMock.getBoardAnalyticsEntities).toHaveBeenCalledTimes(1);
  });
});
