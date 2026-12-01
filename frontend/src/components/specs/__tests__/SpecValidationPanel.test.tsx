import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ComponentProps } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { SpecValidationPanel } from '../SpecValidationPanel';
import { subscribeContextualHelp } from '@/components/help/contextualHelp';

const apiMock = vi.hoisted(() => ({
  getValidationCycle: vi.fn(),
  getValidationTechnicalAudit: vi.fn(),
  getSpecChecklistState: vi.fn(),
  getCurrentSpecValidation: vi.fn(),
  listSpecValidations: vi.fn(),
}));

vi.mock('@/services/api', () => ({
  useDashboardApi: () => apiMock,
}));

vi.mock('@/components/quality', () => ({
  QualityPanel: () => <div data-testid="quality-detail" />,
}));

vi.mock('../SpecChecklistPanel', () => ({
  SpecChecklistPanel: () => (
    <div data-testid="checklist-detail">
      <input aria-label="Cached checklist draft" defaultValue="draft" />
    </div>
  ),
}));

vi.mock('../SpecValidationHistoryPanel', async () => {
  const React = await import('react');
  return {
    SpecValidationHistoryPanel: ({ view }: { view: 'current' | 'previous' }) => {
      React.useEffect(() => {
        if (view === 'current') {
          void apiMock.getCurrentSpecValidation('spec-1');
        } else {
          void apiMock.listSpecValidations('spec-1');
        }
      }, [view]);
      return <div data-testid={`validation-detail-${view}`} />;
    },
  };
});

vi.mock('@/components/policy-compliance', () => ({
  PolicyCompliancePanel: ({
    lifecycleSnapshot,
  }: {
    lifecycleSnapshot?: { applicable_bindings: unknown[] } | null;
  }) => (
    <div
      data-testid="policy-detail"
      data-applicable-bindings={lifecycleSnapshot?.applicable_bindings.length ?? 0}
    />
  ),
  projectPolicyTransitions: (transitions: Array<{
    policy_compliance?: boolean;
    policy_compliance_decision?: { allowed: boolean | null } | null;
  }>) => ({
    governed: transitions
      .filter((transition) => transition.policy_compliance)
      .map((transition) => ({ decision: transition.policy_compliance_decision })),
    ungoverned: transitions.filter((transition) => !transition.policy_compliance),
  }),
}));

const checklistFromEditionOne = {
  status: 'current',
  subject: { spec_edition: 1 },
  binding: { mode: 'blocking' },
  current_receipt: { spec_edition: 1 },
  gate: { allowed: true },
};

const failedValidation = {
  id: 'validation-2',
  spec_id: 'spec-1',
  board_id: 'board-1',
  reviewer_id: 'reviewer-1',
  reviewer_name: 'Reviewer',
  completeness: 70,
  completeness_justification: 'Missing required detail.',
  assertiveness: 70,
  assertiveness_justification: 'Statements remain tentative.',
  ambiguity: 40,
  ambiguity_justification: 'Important behavior is unclear.',
  general_justification: 'The current edition needs another pass.',
  recommendation: 'reject',
  outcome: 'failed',
  threshold_violations: ['Completeness must be at least 80.'],
  created_at: '2026-08-11T12:00:00Z',
  edition: 2,
  lifecycle_state: 'current',
};

const failedCycle = {
  subject_type: 'spec',
  subject_id: 'spec-1',
  edition: 2,
  subject_status: 'validated',
  visible_sections: [
    'spec_validation',
    'requirement_lint',
    'curated_checklist',
    'policy_compliance',
  ],
  cycle_state: 'completed',
  current_result: {
    result_id: 'validation-2',
    result_type: 'spec_validation',
    subject_edition: 2,
    status: 'failed',
    summary: { recommendation: 'reject' },
  },
  previous_result_count: 3,
  previous_results: [],
  submission_fence: {
    expected_validation_edition: 2,
    expected_subject_version: 8,
    expected_head_revision: 1,
  },
  checks: [
    { result_type: 'requirement_lint', status: 'not_started', summary: 'Not started', details: {} },
    { result_type: 'curated_checklist', status: 'not_started', summary: 'Not started', details: {} },
    {
      result_type: 'policy_compliance',
      status: 'needs_attention',
      summary: 'Needs attention',
      details: {
        counts: {
          applicable: 1,
          completed: 1,
          passed: 0,
          failed: 1,
          waived: 0,
          skipped: 0,
          pending: 0,
          context_only: 0,
          inconsistent: 0,
          scope_inconsistent: 0,
          blocking: 1,
          advisory: 0,
          blocking_failed: 1,
          blocking_pending: 0,
          advisory_failed: 0,
          advisory_pending: 0,
          failed_metrics: 1,
          waived_metrics: 0,
          unwaived_failed_metrics: 1,
        },
        applicable_bindings: [{
          binding_id: 'binding-blocking',
          guideline_id: 'guideline-blocking',
          revision_id: 'revision-blocking',
          title: 'Blocking policy',
          enforcement: 'blocking',
          minimum_confidence: 80,
          status: 'failed',
          failed_metric_count: 1,
          waived_metric_count: 0,
          unwaived_failed_metric_count: 1,
          metrics: [{
            metric_id: 'metric-blocking',
            code: 'quality.blocking',
            title: 'Blocking metric',
            description: 'Frozen description.',
            description_truncated: false,
            evaluation_rubric: 'Frozen rubric.',
            evaluation_rubric_truncated: false,
            assessment_outcome: 'failed',
            direction: 'minimum',
            default_threshold: 80,
            effective_threshold: 80,
            threshold_source: 'default',
          }],
        }],
      },
    },
  ],
  remaining_actions: ['record_requirement_lint'],
};

function renderPanel(
  overrides: Partial<ComponentProps<typeof SpecValidationPanel>> = {},
  openDetails = true,
) {
  const result = render(
    <SpecValidationPanel
      boardId="board-1"
      specId="spec-1"
      specVersion={8}
      specEdition={2}
      specStatus="validated"
      canReadChecklist
      canExecuteChecklist
      canReadValidation
      canReadQuality
      specArchived={false}
      {...overrides}
    />,
  );
  if (openDetails) fireEvent.click(screen.getByRole('button', { name: 'Details' }));
  return result;
}

function summaryState(testId: string): string | null {
  return screen.getByTestId(testId).querySelector('[data-state]')
    ?.getAttribute('data-state') ?? null;
}

describe('SpecValidationPanel lifecycle edition projection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMock.getValidationCycle.mockResolvedValue(failedCycle);
    apiMock.getValidationTechnicalAudit.mockResolvedValue({
      subject_type: 'spec',
      subject_id: 'spec-1',
      result_id: 'validation-2',
      result_type: 'spec_validation',
      subject_edition: 2,
      technical_audit: {
        receipt_id: 'validation-receipt-2',
        subject_version: 8,
        head_revision: 1,
        digests: {},
        visible_exception_types: [],
        exceptions: [],
      },
    });
    apiMock.getSpecChecklistState.mockResolvedValue(checklistFromEditionOne);
    apiMock.getCurrentSpecValidation.mockResolvedValue({
      spec_id: 'spec-1',
      edition: 2,
      lifecycle_state: 'current',
      current_validation: failedValidation,
      previous_count: 3,
    });
    apiMock.listSpecValidations.mockResolvedValue({
      spec_id: 'spec-1',
      current_validation_id: 'validation-2',
      validations: [],
    });
  });

  it('loads only the overall summary before Details is opened and preserves drafts when collapsed', async () => {
    apiMock.getValidationCycle.mockResolvedValue({ ...failedCycle, validation_summary: {
      contract_version: 'validation-summary/v1', edition: 2, verdict: 'not_validated',
      planning_state: 'blocked', reason_code: 'decomposition_required', blockers_count: 1,
      exception_count: 0, next_action: null,
    } });
    renderPanel({}, false);
    expect(await screen.findByText('Spec not yet validated')).toBeInTheDocument();
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
    expect(apiMock.listSpecValidations).not.toHaveBeenCalled();
    const details = screen.getByRole('button', { name: 'Details' });
    expect(details).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(details);
    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Cached checklist draft' }), { target: { value: 'Retained draft' } });
    fireEvent.click(details);
    expect(details).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
    fireEvent.click(details);
    expect(screen.getByRole('textbox', { name: 'Cached checklist draft' })).toHaveValue('Retained draft');
    expect(apiMock.listSpecValidations).not.toHaveBeenCalled();
  });

  it('never promotes a quality success or an older server response to a global validation verdict', async () => {
    apiMock.getValidationCycle.mockResolvedValue({ ...failedCycle, current_result: { ...failedCycle.current_result, status: 'success' } });
    renderPanel({}, false);
    expect(await screen.findByText('Validation could not be confirmed')).toBeInTheDocument();
    expect(screen.queryByText('Spec validated')).not.toBeInTheDocument();
  });

  it('offers contextual help without opening Details or requesting protected assessment history', () => {
    const listener = vi.fn();
    const unsubscribe = subscribeContextualHelp(listener);
    renderPanel({ canReadValidation: false, canReadQuality: false, canReadChecklist: false }, false);
    const help = screen.getByRole('button', { name: 'How validation works' });
    help.focus();
    expect(help).toHaveFocus();
    fireEvent.click(help);
    expect(listener).toHaveBeenCalledWith({ sectionId: 'spec-validation' });
    expect(screen.getByRole('button', { name: 'Details' })).toHaveAttribute('aria-expanded', 'false');
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
    expect(apiMock.listSpecValidations).not.toHaveBeenCalled();
    unsubscribe();
  });

  it('opens the pending section and moves focus to its tab from the single authorized action', async () => {
    apiMock.getValidationCycle.mockResolvedValue({ ...failedCycle, validation_summary: {
      contract_version: 'validation-summary/v1', edition: 2, verdict: 'not_validated',
      planning_state: 'blocked', reason_code: 'checklist_required', blockers_count: 1,
      exception_count: 0, next_action: 'complete_curated_checklist',
    }, planning_readiness: { state: 'blocked', components: [{
      key: 'curated_checklist', state: 'blocked', mode: 'blocking', applicable: true,
      native_result: 'missing', result_ids: [], reason_codes: [], message: null,
      next_action: 'complete_curated_checklist',
    }] } });
    renderPanel({}, false);
    fireEvent.click(await screen.findByRole('button', { name: 'Review pending check' }));
    const tab = screen.getByRole('tab', { name: 'Checklist' });
    expect(tab).toHaveAttribute('aria-selected', 'true');
    expect(tab).toHaveFocus();
    expect(screen.getByRole('button', { name: 'Details' })).toHaveAttribute('aria-expanded', 'true');
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
  });

  it('renders the three accessible subtabs in product order and keeps current-edition states', async () => {
    renderPanel();

    const tabs = within(screen.getByRole('tablist', {
      name: 'Spec validation sections',
    })).getAllByRole('tab');
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      'Spec Validation',
      'Checklist',
      'Requirement lint',
    ]);
    expect(tabs[0]).toHaveAttribute('aria-selected', 'true');
    await waitFor(() => expect(
      screen.getByTestId('spec-validation-current').querySelector('[data-state]'),
    ).toHaveAttribute('data-state', 'failed'));

    fireEvent.click(tabs[1]);
    expect(summaryState('spec-validation-checklist-summary')).toBe('not_started');
    fireEvent.click(tabs[2]);
    expect(summaryState('spec-validation-lint-summary')).toBe('not_started');
    expect(screen.queryByTestId('spec-validation-policy-summary')).not.toBeInTheDocument();
    expect(screen.queryByText(/stale/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/receipt/i)).not.toBeInTheDocument();
    expect(apiMock.getValidationCycle).toHaveBeenCalledTimes(1);
    expect(apiMock.getSpecChecklistState).not.toHaveBeenCalled();
    expect(apiMock.getCurrentSpecValidation).toHaveBeenCalledTimes(1);
    expect(apiMock.getValidationTechnicalAudit).not.toHaveBeenCalled();
  });

  it('does not infer Failed when a post-validation Spec has no current result', async () => {
    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      subject_status: 'validated',
      edition: 2,
      cycle_state: 'completed',
      current_result: null,
      previous_result_count: 2,
    });

    renderPanel({
      canReadChecklist: false,
      canReadQuality: false,
    });

    await waitFor(() => expect(
      screen.getByTestId('spec-validation-current').querySelector('[data-state]'),
    ).toHaveAttribute('data-state', 'needs_attention'));
  });

  it('keeps unavailable planning authority distinct from a negative opinion and recovers on refresh', async () => {
    const unavailable = {
      state: 'unavailable', blocked_actions: ['promote_to_validated'],
      components: [{
        key: 'spec_validation', state: 'unavailable', mode: null, applicable: null,
        native_result: null, result_ids: [], reason_codes: ['spec_validation_authority_invalid'],
        message: null, next_action: null,
      }],
    };
    apiMock.getValidationCycle.mockResolvedValue({ ...failedCycle, planning_readiness: unavailable });
    renderPanel();
    await screen.findByText('Planning readiness unavailable');
    const summary = screen.getByTestId('spec-planning-summary');
    expect(summary).toHaveTextContent('This does not count as approval');
    fireEvent.click(within(summary).getByText('Review planning checks'));
    fireEvent.click(within(summary).getByText('Spec quality'));
    expect(within(summary).getByText('spec validation authority invalid')).toBeVisible();
    expect(within(summary).queryByText('Required')).not.toBeInTheDocument();
    expect(within(summary).queryByRole('button', { name: 'Review Spec quality' })).not.toBeInTheDocument();
    // The aggregate neither invents a failed review nor removes native history.
    expect(screen.getByTestId('validation-detail-current')).toBeVisible();
    expect(screen.getByTestId('spec-validation-previous-toggle')).toBeVisible();

    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      planning_readiness: {
        state: 'blocked', blocked_actions: ['promote_to_validated'],
        components: [{
          ...unavailable.components[0], state: 'blocked', mode: 'blocking', applicable: true,
          native_result: 'failed', result_ids: ['validation-2'], reason_codes: ['spec_validation_failed'],
          next_action: 'submit_spec_validation',
        }],
      },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Refresh validation cycle' }));
    await screen.findByText('Planning needs attention');
    expect(within(screen.getByTestId('spec-planning-summary')).getByText('Required')).toBeInTheDocument();
    expect(within(screen.getByTestId('spec-planning-summary')).getByRole('button', {
      name: 'Review Spec quality',
    })).toBeInTheDocument();
  });

  it('does not label skipped Code Evidence as Off when its native projection is unavailable', async () => {
    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      planning_readiness: {
        state: 'unavailable', blocked_actions: ['promote_to_validated'],
        components: [{
          key: 'code_evidence', state: 'unavailable', mode: null, applicable: null,
          native_result: null, result_ids: [], reason_codes: ['code_traceability_projection_incomplete'],
          message: null, next_action: null,
        }],
      },
    });
    renderPanel({ onReviewPlanningComponent: vi.fn() });
    await screen.findByText('Planning readiness unavailable');
    const summary = screen.getByTestId('spec-planning-summary');
    fireEvent.click(within(summary).getByText('Review planning checks'));
    fireEvent.click(within(summary).getByText('Code evidence'));
    expect(within(summary).queryByText('Off')).not.toBeInTheDocument();
    expect(within(summary).getByText('code traceability projection incomplete')).toBeVisible();
    expect(within(summary).queryByRole('button', { name: 'Review Code evidence' })).not.toBeInTheDocument();
  });

  it('describes a legacy completed state as recorded instead of needing attention', async () => {
    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      current_result: {
        ...failedCycle.current_result,
        status: 'completed',
      },
    });

    renderPanel({
      canReadChecklist: false,
      canReadQuality: false,
    });

    expect(await screen.findByText('Edition 2 validation is recorded'))
      .toBeInTheDocument();
    expect(screen.queryByText('Edition 2 needs attention'))
      .not.toBeInTheDocument();
    expect(
      screen.getByTestId('spec-validation-current').querySelector('[data-state]'),
    ).toHaveAttribute('data-state', 'completed');
  });

  it('keeps validation results and technical audit hidden from a checklist-only reader', async () => {
    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      current_result: null,
      previous_result_count: 0,
      previous_results: [],
      checks: [failedCycle.checks[1]],
      remaining_actions: ['run_curated_checklist'],
    });

    renderPanel({
      canReadValidation: false,
      canReadQuality: false,
    });

    const checklistTab = await screen.findByRole('tab', { name: 'Checklist' });
    expect(checklistTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByTestId('checklist-detail')).toBeInTheDocument();
    expect(screen.queryByTestId('spec-validation-current')).not.toBeInTheDocument();
    expect(screen.queryByTestId('spec-validation-previous-toggle')).not.toBeInTheDocument();
    expect(screen.queryByTestId('spec-validation-technical-audit-toggle'))
      .not.toBeInTheDocument();
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
    expect(apiMock.listSpecValidations).not.toHaveBeenCalled();
    expect(apiMock.getValidationTechnicalAudit).not.toHaveBeenCalled();
  });

  it('omits legacy Policy Compliance results from the evaluation workspace', async () => {
    renderPanel();
    await screen.findByTestId('spec-validation-current');
    expect(screen.queryByRole('tab', { name: 'Policy Compliance' }))
      .not.toBeInTheDocument();
    expect(screen.queryByTestId('policy-audit')).not.toBeInTheDocument();
  });

  it('presents a disabled checklist as Not required instead of Needs attention', async () => {
    apiMock.getValidationCycle.mockResolvedValue({
      ...failedCycle,
      checks: failedCycle.checks.map((check) => check.result_type === 'curated_checklist'
        ? { ...check, status: 'off', summary: 'Not required' }
        : check),
    });

    renderPanel();

    fireEvent.click(await screen.findByRole('tab', { name: 'Checklist' }));
    const summary = screen.getByTestId('spec-validation-checklist-summary');
    expect(summaryState('spec-validation-checklist-summary')).toBe('completed');
    expect(within(summary).getByText('Not required')).toBeInTheDocument();
    expect(summary).toHaveTextContent('Checklist is disabled for this board.');
    expect(within(summary).queryByText('Needs attention')).not.toBeInTheDocument();
  });

  it('lazy-mounts subtabs, preserves a checklist draft and keeps validation audit bounded', async () => {
    renderPanel();
    await screen.findByTestId('spec-validation-current');
    expect(screen.queryByTestId('checklist-detail')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));
    expect(screen.getByTestId('checklist-detail')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Cached checklist draft'), {
      target: { value: 'retained draft' },
    });

    fireEvent.click(screen.getByRole('tab', { name: 'Spec Validation' }));
    expect(screen.getByTestId('checklist-detail')).not.toBeVisible();
    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));
    expect(screen.getByTestId('checklist-detail')).toBeVisible();
    expect(screen.getByLabelText('Cached checklist draft')).toHaveValue(
      'retained draft',
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Spec Validation' }));
    const auditToggle = screen.getByTestId(
      'spec-validation-technical-audit-toggle',
    );
    expect(screen.queryByText('validation-receipt-2')).not.toBeInTheDocument();
    expect(screen.queryByText('subject r8 · head r1')).not.toBeInTheDocument();
    fireEvent.click(auditToggle);
    await waitFor(() => expect(
      apiMock.getValidationTechnicalAudit,
    ).toHaveBeenCalledTimes(1));
    expect(screen.getByText('validation-receipt-2')).toBeInTheDocument();
    expect(screen.getByText('subject r8 · head r1')).toBeInTheDocument();
    fireEvent.click(auditToggle);
    fireEvent.click(auditToggle);
    expect(apiMock.getValidationTechnicalAudit).toHaveBeenCalledTimes(1);

    const currentCard = screen.getByTestId('spec-validation-current');
    expect(within(currentCard).queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByTestId('validation-detail-current')).toBeVisible();
    expect(apiMock.getCurrentSpecValidation).toHaveBeenCalledTimes(1);

    const previousToggle = screen.getByTestId('spec-validation-previous-toggle');
    expect(apiMock.listSpecValidations).not.toHaveBeenCalled();
    fireEvent.click(previousToggle);
    await waitFor(() => expect(apiMock.listSpecValidations).toHaveBeenCalledTimes(1));
    fireEvent.click(previousToggle);
    fireEvent.click(previousToggle);
    expect(apiMock.listSpecValidations).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Refresh validation cycle' }));
    await waitFor(() => expect(apiMock.getCurrentSpecValidation).toHaveBeenCalledTimes(2));
    expect(apiMock.listSpecValidations).toHaveBeenCalledTimes(2);
  });
});
