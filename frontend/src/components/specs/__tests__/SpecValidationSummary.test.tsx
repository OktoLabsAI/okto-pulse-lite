import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { SpecPlanningReadiness, SpecValidationSummary } from '@/types';
import { SpecPlanningSummary, SpecValidationSummaryCard } from '../SpecPlanningSummary';

const summary: SpecValidationSummary = {
  contract_version: 'validation-summary/v1', edition: 2, verdict: 'validated',
  planning_state: 'ready', reason_code: 'validation_completed',
  blockers_count: 0, exception_count: 0, next_action: null,
};

describe('Canonical validation result', () => {
  it.each([
    ['validated', 'Spec validated'],
    ['validated_with_exception', 'Spec validated with exceptions'],
    ['ready_to_conclude', 'Ready to conclude validation'],
    ['not_validated', 'Spec not yet validated'],
    ['unavailable', 'Validation could not be confirmed'],
    ['not_required', 'Validation not required'],
  ] as const)('presents the server verdict %s without inferring a lifecycle', (verdict, title) => {
    render(<SpecValidationSummaryCard summary={{ ...summary, verdict }} edition={2} loading={false} />);
    expect(screen.getByRole('heading', { name: title })).toBeInTheDocument();
  });

  it('does not use approval of an earlier edition or reveal its counts', () => {
    render(<SpecValidationSummaryCard summary={{ ...summary, edition: 1, exception_count: 7 }} edition={2} loading={false} />);
    expect(screen.getByText('Validation could not be confirmed')).toBeInTheDocument();
    expect(screen.queryByText(/7 recorded/)).not.toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Validation succeeded' })).not.toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Validation unavailable' })).toBeInTheDocument();
  });

  it.each([
    ['validated', 'Validation succeeded', 'lucide-circle-check'],
    ['validated_with_exception', 'Validation succeeded', 'lucide-circle-check'],
    ['not_validated', 'Validation not complete', 'lucide-circle-x'],
    ['ready_to_conclude', 'Validation not complete', 'lucide-circle-x'],
    ['unavailable', 'Validation unavailable', 'lucide-circle-help'],
    ['not_required', 'Validation not required', 'lucide-circle-minus'],
  ] as const)('shows an accessible status icon for %s', (verdict, label, iconClass) => {
    render(<SpecValidationSummaryCard summary={{ ...summary, verdict }} edition={2} loading={false} />);
    expect(screen.getByRole('img', { name: label })).toHaveClass(iconClass);
  });

  it('requires both a server action and a permitted callback', () => {
    const { rerender } = render(<SpecValidationSummaryCard summary={summary} edition={2} loading={false} onAction={vi.fn()} />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    rerender(<SpecValidationSummaryCard summary={{ ...summary, next_action: 'submit_spec_validation' }} edition={2} loading={false} />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});

describe('Planning readiness explanations', () => {
  it.each([
    ['Task decomposition', 'decomposition', 'off', true, 'off', 'decomposition_disabled_by_board_policy',
      'Off', 'Board policy does not require a Task decomposition review.'],
    ['Task decomposition', 'decomposition', 'off', true, 'off', 'decomposition_disabled_by_spec_exception',
      'Off', 'A recorded exception skips Task decomposition review for this Spec.'],
    ['Architecture', 'architecture', 'off', true, 'off', 'architecture_not_required_by_board_policy',
      'Off', 'Board policy does not require Architecture for Spec validation.'],
    ['Architecture', 'architecture', 'blocking', false, 'not_applicable', 'architecture_marked_not_applicable',
      'Not applicable', 'Architecture was marked not applicable on this Spec.'],
    ['Resource allocation', 'resource_coverage', 'off', true, 'off', 'resource_task_coverage_disabled_by_board_policy',
      'Off', 'The Board has disabled resource task coverage.'],
    ['Resource allocation', 'resource_coverage', 'off', true, 'off', 'spec_validation_disabled_by_board_policy',
      'Off', 'The Board has disabled Spec validation.'],
    ['Policy compliance', 'policy_compliance', 'off', false, 'not_applicable', null,
      'Not applicable', 'not applicable'],
    ['Test planning', 'test_card_coverage', 'off', false, 'off', 'disabled_by_board_policy',
      'Off', 'disabled by board policy'],
  ] as const)('shows %s (%s) with its explanation', (
    label, key, mode, applicable, nativeResult, reason, status, explanation,
  ) => {
    const readiness: SpecPlanningReadiness = { state: 'ready', blocked_actions: [], components: [{
      key, state: 'ready', mode, applicable, native_result: nativeResult,
      result_ids: [], reason_codes: reason ? [reason] : [], message: null, next_action: null,
    }] };
    render(<SpecPlanningSummary readiness={readiness} loading={false} />);
    fireEvent.click(screen.getByText('Review planning checks'));
    const check = screen.getByText(label).closest('details')!;
    expect(within(check).getByText(status)).toBeVisible();
    fireEvent.click(within(check).getByText(label));
    expect(within(check).getByText(explanation)).toBeVisible();
  });
});
