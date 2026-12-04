import { render, screen, waitFor, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { TestDeliveryOverview } from '@/components/code-traceability/TestDeliveryOverview';
import { QualityGatePreviewPanel } from '@/components/quality/QualityGatePreview';
import type { DeliveryEvidenceProjection } from '@/types/delivery-evidence';

const api = vi.hoisted(() => ({ getCurrentQualityAssessment: vi.fn() }));
vi.mock('@/services/api', () => ({ useDashboardApi: () => api }));

it('shows recorded Test Card outcomes and counts current runs', () => {
  const projection = {
    candidates: [{ kind: 'test', card_id: 'focused-card', id: 'scenario-new', label: 'Current run scenario' }],
    records: [],
    tests: [],
  } as unknown as DeliveryEvidenceProjection;
  const view = render(<TestDeliveryOverview cardId="focused-card" data={projection} />);
  const outcomes = within(screen.getByRole('region', { name: 'Recorded test outcomes' }));
  expect(outcomes.getByText('0 recorded · 0 current')).toBeVisible();
  expect(outcomes.getByText(/A run is available/)).toBeVisible();

  const withOutcomes = {
    ...projection,
    tests: [
      { id: 'stored-old', card_id: 'focused-card', scenario_id: 'scenario-old', result: 'failed', current_verified_run: false },
      { id: 'stored-new', card_id: 'focused-card', scenario_id: 'scenario-new', result: 'passed', current_verified_run: true },
      { id: 'other-card-result', card_id: 'other-card', scenario_id: 'another-card-scenario', result: 'passed', current_verified_run: true },
    ],
  } as DeliveryEvidenceProjection;
  view.rerender(<TestDeliveryOverview cardId="focused-card" data={withOutcomes} />);
  expect(outcomes.getByText('2 recorded · 1 current')).toBeVisible();
  expect(outcomes.getByText('Current run scenario')).toBeVisible();
  expect(outcomes.getByText('scenario-old', { selector: 'summary span' })).toBeVisible();
  expect(outcomes.getByText('Not current')).toBeVisible();
  expect(outcomes.queryByText('another-card-scenario')).toBeNull();
});

it('loads the native gate preview only when enabled and handles refresh failure', async () => {
  api.getCurrentQualityAssessment.mockReset().mockResolvedValueOnce({
    currentness: 'previous',
    stale_reasons: ['subject_edition_changed'],
    gate_preview: {
      applicable: true, enabled: true, allowed: false, skipped: false,
      reason_code: 'ambiguity_assessment_stale', score: 2, threshold: 3,
    },
  }).mockRejectedValueOnce(new Error('Fixture request failed'));
  const view = render(<QualityGatePreviewPanel subjectType="ideation" subjectId="fixture" canRead={false} />);
  expect(api.getCurrentQualityAssessment).not.toHaveBeenCalled();
  view.rerender(<QualityGatePreviewPanel subjectType="ideation" subjectId="fixture" canRead />);
  expect(await screen.findByTestId('quality-gate-preview-status')).toHaveTextContent('current-edition assessment required');
  expect(api.getCurrentQualityAssessment).toHaveBeenCalledWith('ideation', 'fixture', 'ambiguity', expect.any(AbortSignal));
  expect(screen.getByTestId('quality-previous-result-guidance')).toBeVisible();

  view.rerender(<QualityGatePreviewPanel subjectType="ideation" subjectId="fixture" canRead refreshKey={1} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Fixture request failed');
  expect(screen.queryByTestId('quality-gate-preview')).toBeNull();
  view.rerender(<QualityGatePreviewPanel subjectType="ideation" subjectId="fixture" canRead={false} />);
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  expect(api.getCurrentQualityAssessment).toHaveBeenCalledTimes(2);
});
