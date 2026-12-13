import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ComponentProps } from 'react';

import type { ProjectStructureNode, Spec, SpecStatus } from '@/types';
import { workspacePage } from '@/testFixtures/effectiveResources';
import { Header } from '@/components/layout/Header';
import { persistedProjection } from '@/components/code-traceability/__tests__/readinessFixture';
import { deliverySummary } from '@/components/code-traceability/__tests__/deliverySummaryFixture';
import type { SpecCoverageResponse } from '../specCoverageTypes';

import { SpecModal } from '../SpecModal';

const workspaceWatch = vi.hoisted(() => ({
  options: null as null | Parameters<typeof import('@/hooks/useWorkspaceRevisions').useWorkspaceRevisions>[0],
}));
vi.mock('@/hooks/useWorkspaceRevisions', () => ({
  useWorkspaceRevisions: (options: NonNullable<typeof workspaceWatch.options>) => {
    workspaceWatch.options = options;
    return 'current';
  },
}));

const apiMock = vi.hoisted(() => ({
  getSpec: vi.fn(),
  activateBoardRuntime: vi.fn(), getSpecCoverage: vi.fn(),
  getScopeProgress: vi.fn(),
  getPersistedReadinessProjection: vi.fn(),
  getDeliverySummary: vi.fn(),
  getIdeation: vi.fn(),
  getRefinement: vi.fn(),
  getProjectStructure: vi.fn(),
  mutateProjectStructure: vi.fn(),
  getCodeTraceabilityProjection: vi.fn(),
  getAllowedTransitions: vi.fn(),
  getValidationCycle: vi.fn(),
  runSpecValidation: vi.fn(),
  getValidationTechnicalAudit: vi.fn(),
  getSpecChecklistState: vi.fn(),
  getCurrentSpecValidation: vi.fn(),
  listSpecEvaluations: vi.fn(),
  listSprints: vi.fn(),
  getArchitectureCandidates: vi.fn(),
  getArchitectureClassifications: vi.fn(),
  getRequirementVerification: vi.fn(),
  updateSpecEntity: vi.fn(),
  createSpecEntity: vi.fn(),
  previewSpecEntityImpact: vi.fn(),
  operateSpecEntity: vi.fn(),
  getDecisionReviews: vi.fn(),
  updateSpec: vi.fn(),
  getEffectiveResources: vi.fn(),
  createSpecKnowledge: vi.fn(),
  listSpecKnowledge: vi.fn(),
}));
const permissionMock = vi.hoisted(() => ({
  allowAll: true,
  allowed: new Set<string>(),
  refresh: vi.fn(),
}));
const boardSettingsMock = vi.hoisted(() => ({
  requireSpecValidation: true,
}));
const coverageMock = vi.hoisted(() => ({ renderReal: false }));

vi.mock('@/adapters', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/adapters')>();
  return {
    ...actual,
    authAdapter: { ...actual.authAdapter, useAuth: () => ({ isSignedIn: false, isLoaded: true }), UserButton: null },
  };
});

vi.mock('@/hooks/useTheme', () => ({
  useTheme: () => ({ theme: 'light', toggle: vi.fn() }),
}));

vi.mock('@/services/api', () => ({
  useDashboardApi: () => apiMock,
}));

vi.mock('@/store/dashboard', () => ({
  useCurrentBoard: () => ({
    id: 'board-1',
    owner_id: null,
    agents: [],
    settings: {
      require_spec_validation:
        boardSettingsMock.requireSpecValidation,
    },
  }),
}));

vi.mock('@/hooks/usePermissions', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/hooks/usePermissions')>();
  return {
    ...actual,
    refreshBoardPermissions: permissionMock.refresh,
    usePermissions: () => ({
      preset: null,
      isLoading: false,
      error: null,
      has: (permission: string) =>
        permissionMock.allowAll ||
        permissionMock.allowed.has(permission),
    }),
  };
});

vi.mock('@/components/traceability', () => ({
  openLineageGraph: vi.fn(),
}));

vi.mock('@/components/architecture', () => ({
  ArchitectureTab: () => <div />,
}));

vi.mock('@/components/resources/ResourceGateSummary', () => ({
  ResourceGateSummary: () => <div />,
}));

vi.mock('@/components/quality', () => ({
  QualityPanel: () => <div data-testid="requirement-lint-panel" />,
}));

vi.mock('@/components/policy-compliance', () => ({
  requirePolicyTransitionEnvelope: (response: {
    allowed_transitions: unknown[];
  }) => response.allowed_transitions,
  readPolicyTransitionRejection: () => null,
  policyTransitionRejectionMessage: () => 'Policy Compliance rejected',
  isAllowedTransitionActionable: (transition: {
    blocked_reason?: string | null;
    policy_compliance?: boolean;
    policy_compliance_decision?: { allowed?: boolean } | null;
  }) => (
    transition.blocked_reason == null
    && (
      transition.policy_compliance === false
      || (
        transition.policy_compliance === true
        && transition.policy_compliance_decision?.allowed === true
      )
    )
  ),
  PolicyCompliancePanel: ({
    boardId,
    entityType,
    subjectId,
  }: {
    boardId: string;
    entityType: string;
    subjectId: string;
  }) => (
    <div
      data-testid="policy-compliance-panel"
      data-board-id={boardId}
      data-entity-type={entityType}
      data-subject-id={subjectId}
    />
  ),
  projectPolicyTransitions: (transitions: Array<{
    to_status: string;
    label: string;
    gate: string;
    policy_compliance: boolean;
    policy_compliance_decision: { allowed: boolean | null } | null;
  }>) => ({
    governed: transitions
      .filter((transition) => transition.policy_compliance)
      .map((transition) => ({
        toStatus: transition.to_status,
        label: transition.label,
        gate: transition.gate,
        blockedReason: null,
        decision: transition.policy_compliance_decision,
      })),
    ungoverned: transitions.filter((transition) => !transition.policy_compliance),
  }),
}));

vi.mock('@/components/shared/ValidationGateOverride', () => ({
  ValidationGateOverride: () => <div />,
}));

vi.mock('@/components/shared/EditableField', () => ({
  EditableField: () => <div />,
}));

vi.mock('../SpecChecklistPanel', () => ({
  SpecChecklistPanel: ({
    canExecute,
    showHistory,
    validationStageActive,
  }: {
    canExecute: boolean;
    showHistory: boolean;
    validationStageActive: boolean;
  }) => (
    <div
      data-testid="checklist-panel"
      data-can-execute={String(canExecute)}
      data-show-history={String(showHistory)}
      data-validation-stage-active={String(validationStageActive)}
    />
  ),
}));

vi.mock('../SpecValidationHistoryPanel', () => ({
  SpecValidationHistoryPanel: ({ view }: { view: 'current' | 'previous' }) => (
    <div data-testid="spec-validation-history" data-view={view} />
  ),
}));

vi.mock('../SpecCoveragePanel', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../SpecCoveragePanel')>();
  return {
    SpecCoveragePanel: (props: ComponentProps<typeof actual.SpecCoveragePanel>) => coverageMock.renderReal
      ? <actual.SpecCoveragePanel {...props} />
      : <div data-testid="coverage-panel" data-revision={props.revision}>
        {props.onSkipDeliveryEvidenceChange && <button onClick={() => props.onSkipDeliveryEvidenceChange!(true)}>Skip delivery gate</button>}
      </div>,
  };
});

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const baseSpec: Spec = {
  execution_contract: { contract_version: 'spec-execution-contract/v1', board_id: 'board-1',
    spec_id: 'spec-validation-tabs', adopted_in_edition: 1, actor_id: 'author', origin: 'new_spec' },
  id: 'spec-validation-tabs',
  board_id: 'board-1',
  ideation_id: null,
  refinement_id: null,
  title: 'Validation navigation spec',
  description: null,
  context: null,
  functional_requirements: [],
  technical_requirements: [],
  acceptance_criteria: [],
  test_scenarios: [],
  business_rules: [],
  api_contracts: [],
  integration_requirements: [],
  observability_requirements: [],
  decisions: [],
  screen_mockups: [],
  mockup_snapshot: 'a'.repeat(64),
  architecture_designs: [],
  skip_test_coverage: false,
  skip_code_evidence_coverage: false,
  status: 'draft',
  edition: 1,
  version: 4,
  assignee_id: null,
  created_by: 'user-1',
  created_at: '2026-07-28T10:00:00Z',
  updated_at: '2026-07-28T10:00:00Z',
  labels: [],
  cards: [],
  knowledge_bases: [],
  qa_items: [],
};

function renderSpec(status: SpecStatus, overrides: Partial<Spec> = {}) {
  apiMock.getSpec.mockResolvedValue({ ...baseSpec, status, ...overrides });

  return render(
    <SpecModal
      specId={baseSpec.id}
      boardId={baseSpec.board_id}
      onClose={vi.fn()}
      onChanged={vi.fn()}
    />,
  );
}

function blockedPolicyDecision() {
  return {
    state: 'policy_compliance_receipt_stale',
    allowed: false,
    policy_compliance_required: true,
    reason_codes: ['policy_compliance_receipt_stale'],
    decision_digest: 'a'.repeat(64),
    fence_digest: 'b'.repeat(64),
    receipt_id: 'receipt-stale',
    currentness: 'stale',
    currentness_reasons: ['subject_content_changed'],
    applicable_rule_count: 2,
    applicable_blocking_rule_count: 1,
    blocking_rule_count: 0,
    waived_rule_count: 0,
    advisory_issue_count: 0,
  };
}

async function openCriteria() {
  fireEvent.click(await screen.findByRole('tab', { name: 'Tests & Verifications' }));
  fireEvent.click(screen.getByRole('tab', { name: /^AC(?:\s|$)/ }));
  const row = screen.queryByRole('article');
  if (row) fireEvent.click(within(row).getAllByRole('button')[0]);
}

describe('SpecModal validation navigation', () => {
  it('exposes only the cancellation dialog as modal until it closes', async () => {
    apiMock.getAllowedTransitions.mockResolvedValue({ allowed_transitions: [{
      to_status: 'cancelled', label: 'Cancelled', blocked_reason: null,
      policy_compliance: false, reason_codes: [], preconditions: [], capabilities: [], effects: ['status_changed'],
    }] });
    renderSpec('draft');
    const specDialog = await screen.findByRole('dialog', { name: baseSpec.title });
    const opener = await within(specDialog).findByRole('button', { name: 'Cancelled' });
    expect(specDialog).toHaveAttribute('aria-modal', 'true');
    opener.focus();
    fireEvent.click(opener);

    const cancellation = screen.getByRole('dialog', { name: 'Cancellation reason required' });
    expect(cancellation).toHaveAttribute('aria-modal', 'true');
    expect(specDialog).not.toHaveAttribute('aria-modal');
    const reason = within(cancellation).getByRole('textbox', { name: 'Cancellation reason' });
    await waitFor(() => expect(reason).toHaveFocus());
    fireEvent.keyDown(reason, { key: 'Escape' });
    expect(cancellation).not.toBeInTheDocument();
    expect(specDialog).toHaveAttribute('aria-modal', 'true');
    expect(opener).toHaveFocus();
  });

  it('refreshes real Coverage in the Spec modal and opens the shared English Help through the application Header', async () => {
    coverageMock.renderReal = true;
    apiMock.getSpec.mockResolvedValue(baseSpec);
    const coverage: SpecCoverageResponse = {
      view: 'coverage', subject_ref: `spec:${baseSpec.id}`, edition: baseSpec.edition,
      authority: 'informational', data_source: 'relational',
      projection_freshness: { state: 'unavailable', graph_generation: null, source_checkpoint: 'source-1',
        projection_checkpoint: null, checked_at: '2026-11-06T00:00:00Z' },
      completeness: { complete_for_scope: false, truncated: false, limitations: [] },
      structure: { authority: 'spec_coverage_summary', interpretation: 'planning_links_not_delivery_proof', complete_for_scope: true,
        summary: { ac_covered: 1, ac_total: 1, fr_covered: 0, fr_total: 1, scenarios_linked: 1, scenarios_total: 1,
          brs_linked: 0, brs_total: 0, contracts_linked: 0, contracts_total: 0, trs_linked: 0, trs_total: 0,
          decisions_planned: 0, decisions_total: 0, irs_linked: 0, irs_total: 0, ors_linked: 0, ors_total: 0 },
        graph: { state: 'unavailable', complete_for_scope: false, expected_nodes: null,
          observed_nodes: null, missing_nodes: null, missing_relations: null } },
      delivery: { state: 'available', authority: 'evaluate_delivery_coverage', complete_for_scope: true,
        counts: { obligations: 8, implementation_proven: 0, verification_proven: 0, observed_obligations: 8,
          decisions: 0, decisions_verified: 0 }, blockers: [], rejected_record_refs: [], interpretation: 'informational' },
      items: [], next_cursor: null,
    };
    const projection = persistedProjection();
    projection.scope = { ...projection.scope, board_id: baseSpec.board_id, spec_id: baseSpec.id,
      spec_edition: baseSpec.edition, spec_version: baseSpec.version };
    const summary = deliverySummary();
    summary.scope = { board_id: baseSpec.board_id, spec_id: baseSpec.id,
      spec_edition: baseSpec.edition, spec_version: baseSpec.version };
    apiMock.getSpecCoverage.mockResolvedValue(coverage);
    apiMock.getPersistedReadinessProjection.mockResolvedValue(projection);
    apiMock.getDeliverySummary.mockResolvedValue(summary);
    const progress = {
      board_id: baseSpec.board_id, spec_id: baseSpec.id, card_id: null,
      spec_revision: baseSpec.version, lifecycle: 'in_progress',
      implementation: { completed: 1, total: 3, percent: 33 },
      validation: { completed: 4, total: 4, percent: 100 },
      verified: { completed: 3, total: 4, percent: 75 },
      blocking_count: 0, items: [], next_cursor: null,
    };
    apiMock.getScopeProgress.mockResolvedValue(progress);
    render(<><Header /><SpecModal specId={baseSpec.id} boardId={baseSpec.board_id}
      onClose={vi.fn()} onChanged={vi.fn()} /></>);

    fireEvent.click(await screen.findByRole('tab', { name: 'Coverage' }));
    expect(await screen.findByRole('progressbar', { name: 'Planning coverage' }))
      .toHaveAttribute('aria-valuemax', '2');
    expect(screen.getByRole('progressbar', { name: 'Planning coverage' })).toHaveAttribute('aria-valuenow', '1');
    expect(await screen.findByText('75%')).toBeVisible();
    expect(apiMock.getSpecCoverage).toHaveBeenCalledTimes(1);
    expect(apiMock.getSpecCoverage.mock.calls[0]).toEqual([baseSpec.board_id, baseSpec.id,
      { graph_mode: 'summary', include_graph: false, include_delivery: false, limit: 200, cursor: undefined }, expect.any(AbortSignal)]);
    fireEvent.click(screen.getByRole('button', { name: 'View Planning coverage details' }));
    expect(screen.getByRole('heading', { name: 'Planning coverage' })).toBeVisible();
    fireEvent.click(screen.getByText('Technical diagnostics'));
    await waitFor(() => expect(apiMock.getSpecCoverage).toHaveBeenCalledTimes(2));
    expect(apiMock.getSpecCoverage.mock.calls[1][2].graph_mode).toBe('detail');

    const nextCoverage = { ...coverage, structure: { ...coverage.structure,
      summary: { ...coverage.structure.summary!, fr_covered: 1 } } };
    apiMock.getSpecCoverage.mockResolvedValue(nextCoverage);
    apiMock.getScopeProgress.mockResolvedValue({
      ...progress, verified: { completed: 2, total: 4, percent: 50 },
    });
    const previousSpecReads = apiMock.getSpec.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(apiMock.getSpecCoverage).toHaveBeenCalledTimes(3));
    expect(apiMock.getSpec.mock.calls.length).toBeGreaterThan(previousSpecReads);
    expect(apiMock.getSpecCoverage.mock.calls[2][2]).toEqual({ graph_mode: 'detail', include_graph: true, include_delivery: false, limit: 200, cursor: undefined });
    expect(apiMock.getPersistedReadinessProjection).toHaveBeenCalledTimes(2);
    expect(apiMock.getDeliverySummary).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('tab', { name: 'Coverage' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('heading', { name: 'Planning coverage' })).toBeVisible();
    expect(screen.queryByRole('progressbar', { name: 'Verification proof' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Back to Coverage' }));
    await screen.findByText('50%');
    expect(screen.getByRole('progressbar', { name: 'Planning coverage' })).toHaveAttribute('aria-valuenow', '2');
    expect(apiMock.getSpecCoverage).toHaveBeenCalledTimes(3);

    const contextualLink = screen.getByRole('button', { name: 'How Coverage works' });
    contextualLink.focus();
    fireEvent.click(contextualLink);
    const contextualHelp = await screen.findByRole('dialog', { name: 'Help Guide' });
    expect(within(contextualHelp).getByLabelText('Help topic')).toHaveValue('spec-coverage');
    const contextualContent = within(contextualHelp).getByRole('heading', { name: 'Spec coverage', level: 1 }).parentElement!;
    for (const text of ['Coverage separates planning from delivery.', 'Select a summary card to open its own view.', 'Back to Coverage',
      'The Refresh button in the Spec modal', 'Pages from different sources or assessment generations are never combined.',
      'The application creates the submission receipt automatically.']) expect(contextualContent).toHaveTextContent(text);
    const helpText = contextualContent.textContent;
    fireEvent.click(within(contextualHelp).getByRole('button', { name: 'Close help' }));
    expect(screen.queryByRole('dialog', { name: 'Help Guide' })).not.toBeInTheDocument();
    expect(contextualLink).toHaveFocus();

    const applicationHeader = screen.getByRole('button', { name: 'Refresh board' }).closest('header')!;
    fireEvent.click(within(applicationHeader).getAllByRole('button')[1]);
    fireEvent.click(screen.getByRole('button', { name: 'Help' }));
    const centralHelp = await screen.findByRole('dialog', { name: 'Help Guide' });
    fireEvent.change(within(centralHelp).getByLabelText('Help topic'), { target: { value: 'spec-coverage' } });
    expect(within(centralHelp).getByRole('heading', { name: 'Spec coverage', level: 1 }).parentElement!.textContent).toBe(helpText);
    expect(apiMock.getSpecCoverage).toHaveBeenCalledTimes(3);
    expect(apiMock.updateSpec).not.toHaveBeenCalled();
  }, 15000);

  it('refreshes Resources without replacing hidden drafts and saves mockups on the reviewed snapshot', async () => {
    apiMock.getSpec.mockResolvedValue(baseSpec);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Resources' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Add Mockup' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Add Mockup' }));
    fireEvent.change(screen.getByPlaceholderText('e.g. Login Page'), { target: { value: 'Local mockup' } });
    fireEvent.change(document.querySelector('textarea')!, { target: { value: '<main>Local</main>' } });
    fireEvent.click(screen.getByRole('tab', { name: /^Knowledge/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add Knowledge' }));
    fireEvent.change(screen.getByLabelText('Knowledge title'), { target: { value: 'Local KB' } });
    const external = { ...baseSpec, mockup_snapshot: 'b'.repeat(64), screen_mockups: [{ id: 'external', title: 'MCP screen', description: null, screen_type: 'page' as const, html_content: '<main>External</main>', order: 0, annotations: null }] };
    apiMock.getSpec.mockResolvedValue(external);
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    expect(screen.getByLabelText('Knowledge title')).toHaveValue('Local KB');
    fireEvent.click(screen.getByRole('tab', { name: /^Mockups/ }));
    expect(screen.getByPlaceholderText('e.g. Login Page')).toHaveValue('Local mockup');
    expect(screen.getByRole('button', { name: 'Add Mockup' })).toBeDisabled();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Review mockup base' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Review mockup base' }));
    fireEvent.click(screen.getByRole('button', { name: 'Use reviewed mockup base' }));
    apiMock.updateSpec.mockImplementation(async (_id, payload) => {
      const saved = { ...external, screen_mockups: payload.screen_mockups, mockup_snapshot: 'c'.repeat(64) };
      apiMock.getSpec.mockResolvedValue(saved);
      return saved;
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add Mockup' }));
    await waitFor(() => expect(apiMock.updateSpec).toHaveBeenCalledOnce());
    expect(apiMock.updateSpec.mock.calls[0][1]).toMatchObject({ expected_spec_version: baseSpec.version, expected_mockup_snapshot: 'b'.repeat(64),
      screen_mockups: [external.screen_mockups[0], expect.objectContaining({ title: 'Local mockup' })] });
    await waitFor(() => expect(screen.queryByPlaceholderText('e.g. Login Page')).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole('tab', { name: /^Knowledge/ }));
    expect(screen.getByLabelText('Knowledge title')).toHaveValue('Local KB');
  }, 15000);

  it('keeps a confirmed mockup write pending when the complete parent read fails', async () => {
    apiMock.getSpec.mockResolvedValue(baseSpec);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Resources' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Add Mockup' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Add Mockup' }));
    fireEvent.change(screen.getByPlaceholderText('e.g. Login Page'), { target: { value: 'Confirmed mockup' } });
    fireEvent.change(document.querySelector('textarea')!, { target: { value: '<main>Confirmed</main>' } });
    apiMock.updateSpec.mockResolvedValue({ ...baseSpec, mockup_snapshot: 'b'.repeat(64) });
    apiMock.getSpec.mockRejectedValue(new Error('Parent unavailable'));
    fireEvent.click(screen.getByRole('button', { name: 'Add Mockup' }));
    await screen.findByText('Mockup changes were saved. Reload the saved result before another change.');
    await screen.findByText('Parent unavailable');
    expect(screen.getByPlaceholderText('e.g. Login Page')).toHaveValue('Confirmed mockup');
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, mockup_snapshot: 'b'.repeat(64) });
    fireEvent.click(screen.getByRole('button', { name: 'Reload saved mockups' }));
    await waitFor(() => expect(screen.queryByPlaceholderText('e.g. Login Page')).not.toBeInTheDocument());
    expect(apiMock.updateSpec).toHaveBeenCalledOnce();
  });

  it('awaits Knowledge parent recovery and preserves input without duplicating its native create', async () => {
    apiMock.getSpec.mockResolvedValue(baseSpec);
    apiMock.createSpecKnowledge.mockResolvedValue({ id: 'kb-new' });
    apiMock.listSpecKnowledge.mockResolvedValue([{ id: 'kb-new', title: 'Local KB' }]);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Resources' }));
    fireEvent.click(screen.getByRole('tab', { name: /^Knowledge/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add Knowledge' }));
    fireEvent.change(screen.getByLabelText('Knowledge title'), { target: { value: 'Local KB' } });
    fireEvent.change(screen.getByLabelText('Knowledge content'), { target: { value: 'Local content' } });
    apiMock.getSpec.mockRejectedValue(new Error('Parent unavailable'));
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await screen.findByText('Parent unavailable');
    expect(screen.getByLabelText('Knowledge content')).toHaveValue('Local content');
    apiMock.getSpec.mockResolvedValue(baseSpec);
    fireEvent.click(screen.getByRole('button', { name: 'Reload saved knowledge' }));
    await waitFor(() => expect(screen.queryByLabelText('Knowledge content')).not.toBeInTheDocument());
    expect(apiMock.createSpecKnowledge).toHaveBeenCalledOnce();
  });

  it('invalidates Coverage after a watched Card change without a Spec version or timestamp bump', async () => {
    renderSpec('draft');
    fireEvent.click(await screen.findByRole('tab', { name: 'Coverage' }));
    const panel = screen.getByTestId('coverage-panel');
    const previous = panel.getAttribute('data-revision');
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    await act(async () => workspaceWatch.options!.onChange({ subjects: [{ subject_type: 'spec', subject_id: baseSpec.id }], initial: false, authorityChanged: false }));
    expect(panel.getAttribute('data-revision')).not.toBe(previous);
    expect(screen.getByRole('tab', { name: 'Coverage' })).toHaveAttribute('aria-selected', 'true');
  });

  it('makes stale Coverage visible and withholds its override until the workspace recovers', async () => {
    renderSpec('draft');
    fireEvent.click(await screen.findByRole('tab', { name: 'Coverage' }));
    expect(screen.getByRole('button', { name: 'Skip delivery gate' })).toBeInTheDocument();
    apiMock.getSpec.mockRejectedValueOnce(new Error('Read failed'));
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    expect(screen.queryByRole('button', { name: 'Skip delivery gate' })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('current data could not be loaded');
    fireEvent.click(screen.getByRole('button', { name: 'Reload current workspace' }));
    await screen.findByRole('button', { name: 'Skip delivery gate' });
    expect(apiMock.updateSpec).not.toHaveBeenCalled();
  });

  it('refreshes derived Card references and origin after an external change without changing the open subtab', async () => {
    const card = { id: 'card-live', title: 'Original Card title', status: 'not_started', priority: 'none', assignee_id: null };
    const initial = { ...baseSpec, ideation_id: 'idea-live', cards: [card] };
    apiMock.getSpec.mockResolvedValue(initial);
    apiMock.getIdeation.mockResolvedValue({ id: 'idea-live', title: 'Original origin', version: 1 });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: /^References/ }));
    const references = within(screen.getByTestId('spec-references-panel'));
    await references.findByText('Original origin');
    fireEvent.click(screen.getByRole('tab', { name: /^Derived cards/ }));
    await screen.findByText('Original Card title');
    apiMock.getSpec.mockResolvedValue({ ...initial, cards: [{ ...card, title: 'Card changed through MCP' }] });
    apiMock.getIdeation.mockResolvedValue({ id: 'idea-live', title: 'Current origin', version: 2 });
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    await screen.findByText('Card changed through MCP');
    expect(screen.getByRole('tab', { name: /^Derived cards/ })).toHaveAttribute('aria-selected', 'true');
    fireEvent.click(screen.getByRole('tab', { name: 'Origin' }));
    await references.findByText('Current origin');
    expect(screen.queryByText('Original origin')).not.toBeInTheDocument();
  });

  const treeNode: ProjectStructureNode = {
    id: 'psn_live', name: 'src', note: 'Original project note', kind: 'folder', parent_id: null, position: 0,
    classification: 'to_be', state: 'planned', status: 'active', interpretation_limit: null,
    task_references: [], test_references: [], evidence_ids: [],
  };
  const treeSnapshot = (version: number, note = treeNode.note) => ({
    contract_version: 'project-structure/v1', state: 'authored', authored: true,
    spec_id: baseSpec.id, spec_version: version, structure_revision: version,
    digest: 'a'.repeat(64), nodes: [{ ...treeNode, note }],
  });

  it('refreshes Project Structure through the watcher without replacing its authored base', async () => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, project_structure: [treeNode], project_structure_revision: 4 });
    apiMock.getProjectStructure.mockResolvedValue(treeSnapshot(4));
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: /^Project Structure/ }));
    const tree = within(await screen.findByTestId('project-structure-tab'));
    await waitFor(() => expect(tree.getByRole('button', { name: 'Refresh' })).toBeEnabled());
    fireEvent.click(tree.getByRole('button', { name: 'Edit' }));
    fireEvent.click(tree.getByRole('button', { name: 'Edit src' }));
    fireEvent.change(tree.getByLabelText(/Note \/ Description/), { target: { value: 'Local authored note' } });
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, version: 5, project_structure_revision: 5, project_structure: [{ ...treeNode, note: 'MCP note' }] });
    apiMock.getProjectStructure.mockResolvedValue(treeSnapshot(5, 'MCP note'));
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    await waitFor(() => expect(tree.getByRole('button', { name: 'Review current structure' })).toBeEnabled());
    expect(tree.getByLabelText(/Note \/ Description/)).toHaveValue('Local authored note');
    expect(tree.getByRole('button', { name: 'Save' })).toBeDisabled();
    fireEvent.click(tree.getByRole('button', { name: 'Review current structure' }));
    apiMock.mutateProjectStructure.mockResolvedValue({ replayed: false, spec_version: 6, structure_revision: 6, affected_node_ids: [treeNode.id], nodes: [{ ...treeNode, note: 'Local authored note' }] });
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, version: 6, project_structure_revision: 6, project_structure: [{ ...treeNode, note: 'Local authored note' }] });
    fireEvent.click(tree.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(apiMock.mutateProjectStructure).toHaveBeenCalledWith(baseSpec.board_id, baseSpec.id, expect.objectContaining({ expected_spec_version: 5, expected_structure_revision: 5 })));
    await waitFor(() => expect(tree.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument());
    await waitFor(() => expect(apiMock.getSpec).toHaveBeenCalledTimes(3));
  });

  it('recovers a failed full Spec read after confirmed tree mutation without repeating the write', async () => {
    apiMock.getSpec.mockResolvedValueOnce({ ...baseSpec, project_structure: [treeNode], project_structure_revision: 4 })
      .mockRejectedValue(new Error('Full Spec unavailable'));
    apiMock.getProjectStructure.mockResolvedValue(treeSnapshot(4));
    apiMock.mutateProjectStructure.mockResolvedValue({ replayed: false, spec_version: 5, structure_revision: 5, affected_node_ids: [treeNode.id], nodes: [{ ...treeNode, note: 'Confirmed note' }] });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: /^Project Structure/ }));
    const tree = within(await screen.findByTestId('project-structure-tab'));
    await waitFor(() => expect(tree.getByRole('button', { name: 'Refresh' })).toBeEnabled());
    fireEvent.click(tree.getByRole('button', { name: 'Edit' }));
    fireEvent.click(tree.getByRole('button', { name: 'Edit src' }));
    fireEvent.change(tree.getByLabelText(/Note \/ Description/), { target: { value: 'Confirmed note' } });
    fireEvent.click(tree.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(tree.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument());
    expect(tree.getByRole('button', { name: 'Add root' })).toBeDisabled();
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, title: 'Current full Spec', version: 5, project_structure_revision: 5, project_structure: [{ ...treeNode, note: 'Confirmed note' }] });
    apiMock.getProjectStructure.mockResolvedValue(treeSnapshot(5, 'Confirmed note'));
    fireEvent.click(tree.getByRole('button', { name: 'Refresh' }));
    await screen.findByText('Current full Spec');
    await waitFor(() => expect(tree.getByRole('button', { name: 'Add root' })).toBeEnabled());
    expect(apiMock.mutateProjectStructure).toHaveBeenCalledOnce();
  });

  it.each(['Decisions'])('subscribes %s after protecting its inspection writer', async tab => {
    apiMock.getSpec.mockResolvedValue(baseSpec);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: tab }));
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
  });

  it('subscribes Integration after protecting its classification writer', async () => {
    apiMock.getSpec.mockResolvedValue(baseSpec);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Integration' }));
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
  });

  it('preserves a Business draft after a native refusal and reviews a watched base before retrying', async () => {
    const rule = { id: 'br-live', title: 'Saved rule', rule: 'Normative condition', when: 'Requested', then: 'Return orders', status: 'active' as const };
    const initial = { ...baseSpec, business_rules: [rule] };
    apiMock.getSpec.mockResolvedValue(initial);
    apiMock.updateSpecEntity.mockResolvedValueOnce({ success: false, error_code: 'version_conflict', error_message: 'Native business version conflict' })
      .mockResolvedValue({ success: true, spec_version: 6 });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: /^Business/ }));
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    fireEvent.click(screen.getByTitle('Edit'));
    fireEvent.change(screen.getByPlaceholderText('Rule title'), { target: { value: 'Local rule draft' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await screen.findByText('Native business version conflict');
    expect(screen.getByDisplayValue('Local rule draft')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    apiMock.getSpec.mockResolvedValue({ ...initial, version: 5, business_rules: [{ ...rule, title: 'Remote saved rule' }] });
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    expect(screen.getByDisplayValue('Local rule draft')).toBeInTheDocument();
    expect(screen.getByText(/Remote saved rule/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Review current base' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(apiMock.updateSpecEntity).toHaveBeenCalledTimes(2));
    expect(apiMock.updateSpecEntity).toHaveBeenLastCalledWith(baseSpec.id, 'business_rule', rule.id, expect.objectContaining({ title: 'Local rule draft' }), 5);
  });

  it('does not offer another Business create when only the confirmed-write refresh fails', async () => {
    apiMock.getSpec.mockResolvedValueOnce(baseSpec).mockRejectedValue(new Error('Read unavailable'));
    apiMock.createSpecEntity.mockResolvedValue({ success: true, spec_version: 5 });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: /^Business/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add Business Rule' }));
    for (const [placeholder, value] of [['Rule title', 'New rule'], ['Rule description — what must be enforced', 'Guard'], ['When: condition...', 'Requested'], ['Then: action/result...', 'Result']]) {
      fireEvent.change(screen.getByPlaceholderText(placeholder), { target: { value } });
    }
    fireEvent.click(screen.getByRole('button', { name: 'Add Rule' }));
    await waitFor(() => expect(screen.queryByDisplayValue('New rule')).not.toBeInTheDocument());
    expect(apiMock.createSpecEntity).toHaveBeenCalledOnce();
    expect(apiMock.createSpecEntity).toHaveBeenCalledWith(baseSpec.id, 'business_rule', expect.objectContaining({ title: 'New rule' }), 4);
  });

  it('reports confirmed supersession without retrying a failed Decision create', async () => {
    const decision = { id: 'dec-live', title: 'Existing choice', rationale: 'Reason', status: 'active' as const };
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, decisions: [decision] });
    apiMock.getDecisionReviews.mockResolvedValue({ board_id: baseSpec.board_id, spec_id: baseSpec.id, decisions: [], complete: true });
    apiMock.previewSpecEntityImpact.mockResolvedValue({ impact_report: { impacted_refs: [] } });
    apiMock.operateSpecEntity.mockResolvedValue({ success: true, spec_version: 5 });
    apiMock.createSpecEntity.mockResolvedValue({ success: false, error_code: 'version_conflict', error_message: 'Changed during create' });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: /^Decisions/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add Decision' }));
    fireEvent.change(screen.getByPlaceholderText("Decision title — e.g. 'Use embedded graph storage over an external graph database'"), { target: { value: 'Successor' } });
    fireEvent.change(screen.getByPlaceholderText('Rationale — why this choice was made'), { target: { value: 'New information' } });
    fireEvent.change(screen.getByRole('combobox'), { target: { value: decision.id } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Decision' }));
    await screen.findByText(/Some changes were saved \(superseded dec-live\)/);
    expect(screen.getByDisplayValue('Successor')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add Decision' })).toBeDisabled();
    expect(apiMock.operateSpecEntity).toHaveBeenCalledOnce();
    expect(apiMock.createSpecEntity).toHaveBeenCalledOnce();
    expect(apiMock.createSpecEntity).toHaveBeenCalledWith(baseSpec.id, 'decision', expect.objectContaining({ title: 'Successor' }), 5);
  });

  it.each(['draft', 'review', 'approved', 'validated', 'in_progress', 'done'] as SpecStatus[])(
    'offers delivery override only in authorized Draft: %s', async status => {
      apiMock.updateSpec.mockResolvedValue({ ...baseSpec, skip_delivery_evidence: true });
      renderSpec(status);
      fireEvent.click(await screen.findByRole('tab', { name: 'Coverage' }));
      await screen.findByTestId('coverage-panel');
      expect(Boolean(screen.queryByRole('button', { name: 'Skip delivery gate' }))).toBe(status === 'draft');
      if (status === 'draft') {
        fireEvent.click(screen.getByRole('button', { name: 'Skip delivery gate' }));
        await waitFor(() => expect(apiMock.updateSpec).toHaveBeenCalledWith(baseSpec.id, { skip_delivery_evidence: true }));
      }
    },
  );

  it.each(['spec.entity.edit_coverage_flags', 'spec.interact_in.draft', 'archived'])(
    'hides delivery override without authority: %s', async missing => {
      permissionMock.allowAll = false;
      permissionMock.allowed = new Set(['board.read', 'spec.entity.read', 'card.entity.read', 'spec.tests.read',
        'spec.integration_requirements.read', 'spec.observability_requirements.read', 'code_traceability.evidence.read',
        'spec.entity.edit_coverage_flags', 'spec.interact_in.draft'].filter(flag => flag !== missing));
      apiMock.getSpec.mockResolvedValue({ ...baseSpec, archived: missing === 'archived' });
      render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
      fireEvent.click(await screen.findByRole('tab', { name: 'Coverage' }));
      await screen.findByTestId('coverage-panel');
      expect(screen.queryByRole('button', { name: 'Skip delivery gate' })).not.toBeInTheDocument();
    },
  );

  it('groups requirement and verification editors without duplicating the old top-level tabs', async () => {
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    const mainTabs = within(screen.getByRole('tablist', { name: 'Spec sections' }));
    expect(mainTabs.queryByRole('tab', { name: 'Rules' })).not.toBeInTheDocument();
    expect(mainTabs.queryByRole('tab', { name: 'Tests' })).not.toBeInTheDocument();
    fireEvent.click(mainTabs.getByRole('tab', { name: 'Requirements & Decisions' }));
    const requirements = within(screen.getByRole('tablist', { name: 'Requirements and decisions sections' }));
    expect(requirements.getAllByRole('tab').map(tab => tab.textContent)).toEqual([
      'Functional', 'Business', 'Integration', 'Observability', 'Technical', 'Contracts', 'Decisions',
    ]);
    expect(screen.getByText('Functional requirements')).toBeInTheDocument();
    fireEvent.click(requirements.getByRole('tab', { name: 'Technical' }));
    expect(mainTabs.queryByRole('tab', { name: 'Technical' })).not.toBeInTheDocument();
    fireEvent.click(mainTabs.getByRole('tab', { name: 'Tests & Verifications' }));
    fireEvent.click(screen.getByRole('tab', { name: 'AC' }));
    expect(screen.getByRole('region', { name: 'Acceptance criteria' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Criterion verification' })).not.toBeInTheDocument();
    await openCriteria();
    expect(screen.getByRole('region', { name: 'Acceptance criteria' })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Criterion verification' })).not.toBeInTheDocument();
    expect(screen.queryByText('Functional requirements')).not.toBeInTheDocument();
  }, 15_000); // This case traverses several full editors, not a latency budget.
  it.each(['draft', 'review', 'approved', 'validated', 'in_progress', 'done'] as SpecStatus[])(
    'allows requirement qualification authoring only in an unarchived authorized Draft: %s', async status => {
      apiMock.getRequirementVerification.mockResolvedValue({
        execution_contract: baseSpec.execution_contract,
        contract_version: 'requirement-verification/v1', board_id: baseSpec.board_id, spec_id: baseSpec.id,
        spec_version: baseSpec.version, spec_edition: baseSpec.edition, population_complete: true,
        population_total: 1, resolved_count: 0, issue_count: 0, next_offset: null,
        items: [{ requirement_type: 'functional_requirement', requirement_id: 'fr-plan', title: 'Block access',
          verification: null, default_proposal: null, criteria_paths: [], blockers: [] }],
      });
      renderSpec(status);
      await openCriteria();
      fireEvent.click(await screen.findByRole('button', { name: 'Review requirement qualification' }));
      await screen.findByRole('heading', { name: 'Block access' });
      expect(Boolean(screen.queryByRole('button', { name: 'Edit qualification fr-plan' }))).toBe(status === 'draft');
    });

  it.each(['spec.structured_entity.functional_requirement.update', 'spec.interact_in.draft', 'archived'])(
    'keeps requirement qualification read-only when authority is absent: %s', async missing => {
      permissionMock.allowAll = false;
      permissionMock.allowed = new Set(['spec.entity.read', 'spec.integration_requirements.read', 'spec.observability_requirements.read', 'spec.structured_entity.functional_requirement.update', 'spec.interact_in.draft'].filter(flag => flag !== missing));
      apiMock.getSpec.mockResolvedValue({ ...baseSpec, archived: missing === 'archived' });
      apiMock.getRequirementVerification.mockResolvedValue({
        execution_contract: baseSpec.execution_contract,
        contract_version: 'requirement-verification/v1', board_id: baseSpec.board_id, spec_id: baseSpec.id,
        spec_version: baseSpec.version, spec_edition: baseSpec.edition, population_complete: true,
        population_total: 1, resolved_count: 0, issue_count: 0, next_offset: null,
        items: [{ requirement_type: 'functional_requirement', requirement_id: 'fr-plan', title: 'Block access',
          verification: null, default_proposal: null, criteria_paths: [], blockers: [] }],
      });
      render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
      await openCriteria();
      fireEvent.click(await screen.findByRole('button', { name: 'Review requirement qualification' }));
      await screen.findByRole('heading', { name: 'Block access' });
      expect(screen.queryByRole('button', { name: 'Edit qualification fr-plan' })).not.toBeInTheDocument();
    });

  it('authors criterion verification through the existing versioned structured writer', async () => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec,
      acceptance_criteria: [{ id: 'ac-plan', text: 'Five attempts block access' }],
      functional_requirements: [{ id: 'fr-plan', text: 'Block access' }],
    });
    apiMock.updateSpecEntity.mockResolvedValue({ success: true, spec_version: 5 });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
      fireEvent.click(await screen.findByRole('button', { name: 'Edit verification ac-plan' }));
    fireEvent.change(screen.getByLabelText('Verification profile'), { target: { value: 'functional' } });
    fireEvent.change(screen.getByLabelText('Requirement to link'), { target: { value: JSON.stringify(['functional_requirement', 'fr-plan']) } });
    fireEvent.click(screen.getByRole('button', { name: 'Add link' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save verification plan' }));
    await waitFor(() => expect(apiMock.updateSpecEntity).toHaveBeenCalledWith(baseSpec.id, 'acceptance_criterion', 'ac-plan', {
      verification_profile: 'functional', requirement_links: [{ requirement_type: 'functional_requirement', requirement_id: 'fr-plan', aspect: null }],
    }, 4));
    await waitFor(() => expect(apiMock.getSpec).toHaveBeenCalledTimes(2));
  });

  it('keeps a Functional draft across a watched Spec reload and submits only after explicit base review', async () => {
    const initial = { ...baseSpec, functional_requirements: [{ id: 'fr-live', title: 'Original title', text: 'Original content' }] };
    apiMock.getSpec.mockResolvedValue(initial);
    apiMock.updateSpecEntity.mockResolvedValue({ success: true, spec_version: 6 });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit fr-live' }));
    fireEvent.change(screen.getByLabelText('Content'), { target: { value: 'Local unsaved content' } });
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    apiMock.getSpec.mockResolvedValue({ ...initial, version: 5, functional_requirements: [{ ...initial.functional_requirements[0], text: 'Remote content' }] });
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    expect(screen.getByLabelText('Content')).toHaveValue('Local unsaved content');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(apiMock.updateSpecEntity).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Review requirement base' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(apiMock.updateSpecEntity).toHaveBeenCalledWith(baseSpec.id, 'functional_requirement', 'fr-live', { title: 'Original title', text: 'Local unsaved content' }, 5));
  });

  it('preserves a structured failure code through the Functional writer', async () => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, functional_requirements: [{ id: 'fr-live', title: 'Original title', text: 'Original content' }] });
    apiMock.updateSpecEntity.mockResolvedValue({ success: false, error_code: 'version_conflict', error_message: 'Native version refusal' });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit fr-live' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await screen.findByText('Native version refusal');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Review requirement base' })).toBeDisabled();
    expect(apiMock.getSpec).toHaveBeenCalledOnce();
  });

  it('keeps an expanded AC verification draft across a watched version change', async () => {
    const initial = { ...baseSpec, acceptance_criteria: [{ id: 'ac-live', title: 'Observable condition', text: 'Initial condition' }],
      functional_requirements: [{ id: 'fr-live', title: 'Obligation', text: 'Initial obligation' }] };
    apiMock.getSpec.mockResolvedValue(initial);
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
    fireEvent.click(screen.getByRole('button', { name: 'Edit verification ac-live' }));
    fireEvent.change(screen.getByLabelText('Verification profile'), { target: { value: 'technical' } });
    apiMock.getSpec.mockResolvedValue({ ...initial, version: 5 });
    await act(async () => workspaceWatch.options!.onChange({ subjects: [], initial: false, authorityChanged: false }));
    expect(screen.getByLabelText('Verification profile')).toHaveValue('technical');
    expect(screen.getByRole('button', { name: 'Save verification plan' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Review verification base' })).toBeEnabled();
    expect(apiMock.updateSpecEntity).not.toHaveBeenCalled();
  });

  it('shows the assigned method and expected observation inside the AC without another criterion list', async () => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec,
      acceptance_criteria: [{ id: 'ac-plan', title: 'Public boundary', text: 'No private imports' }],
      test_scenarios: [
        { id: 'ts-plan', title: 'Inspect imports', linked_criteria: ['ac-plan'], verification_method: 'inspection', then: 'Only public ports' },
        { id: 'ts-other', title: 'Unrelated scenario', linked_criteria: ['ac-other'], verification_method: 'automated_test', then: 'Other outcome' },
      ],
    });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(screen.getByText('Method: inspection')).toBeInTheDocument();
    expect(screen.getByText('Expected observation: Only public ports')).toBeInTheDocument();
    expect(screen.queryByText('Unrelated scenario')).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Criterion verification' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Manage scenarios' }));
    expect(within(screen.getByRole('tablist', { name: 'Tests and verifications sections' })).getByRole('tab', { name: /^Tests(?:\s|$)/ })).toHaveAttribute('aria-selected', 'true');
    expect(apiMock.updateSpecEntity).not.toHaveBeenCalled();
  });

  it('does not reveal scenario methods without test read permission', async () => {
    permissionMock.allowAll = false;
    permissionMock.allowed = new Set(['spec.entity.read']);
    apiMock.getSpec.mockResolvedValue({ ...baseSpec,
      acceptance_criteria: [{ id: 'ac-plan', text: 'Condition' }],
      test_scenarios: [{ id: 'ts-plan', title: 'Restricted scenario', linked_criteria: ['ac-plan'], verification_method: 'inspection', then: 'Restricted observation' }],
    });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
    expect(screen.queryByRole('region', { name: 'Verification scenarios' })).not.toBeInTheDocument();
    expect(screen.queryByText('Restricted observation')).not.toBeInTheDocument();
  });

  it.each(['review', 'approved', 'validated', 'in_progress', 'done'] as SpecStatus[])('keeps criterion qualification read-only in %s', async status => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, status,
      acceptance_criteria: [{ id: 'ac-plan', text: 'Five attempts block access' }],
    });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
      await screen.findByRole('region', { name: 'AC verification' });
    expect(screen.queryByRole('button', { name: 'Edit verification ac-plan' })).not.toBeInTheDocument();
  });

  it.each(['spec.structured_entity.acceptance_criterion.update', 'spec.interact_in.draft'])(
    'keeps criterion qualification read-only without %s', async missing => {
      permissionMock.allowAll = false;
      permissionMock.allowed = new Set(['spec.entity.read', 'spec.structured_entity.acceptance_criterion.update', 'spec.interact_in.draft'].filter(flag => flag !== missing));
      apiMock.getSpec.mockResolvedValue({ ...baseSpec, acceptance_criteria: [{ id: 'ac-plan', text: 'Condition' }] });
      render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
      await openCriteria();
      await screen.findByRole('region', { name: 'AC verification' });
      expect(screen.queryByRole('button', { name: 'Edit verification ac-plan' })).not.toBeInTheDocument();
    },
  );

  it('keeps archived Draft criterion qualification read-only', async () => {
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, archived: true, acceptance_criteria: [{ id: 'ac-plan', text: 'Condition' }] });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={vi.fn()} onChanged={vi.fn()} />);
    await openCriteria();
      await screen.findByRole('region', { name: 'AC verification' });
    expect(screen.queryByRole('button', { name: 'Edit verification ac-plan' })).not.toBeInTheDocument();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    coverageMock.renderReal = false;
    apiMock.getEffectiveResources.mockImplementation((board, type, id, options) => Promise.resolve(workspacePage(board, type, id, options.resource_type, [], options.profile)));
    apiMock.getCodeTraceabilityProjection.mockResolvedValue({ evidence: [] });
    permissionMock.refresh.mockReset();
    permissionMock.allowAll = true;
    permissionMock.allowed = new Set();
    boardSettingsMock.requireSpecValidation = true;
    apiMock.getAllowedTransitions.mockResolvedValue({
      allowed_transitions: [],
    });
    apiMock.getSpecChecklistState.mockResolvedValue({
      status: 'not_started',
      subject: { spec_edition: 1 },
      binding: { mode: 'blocking' },
      current_receipt: null,
      gate: { allowed: false },
    });
    apiMock.getValidationCycle.mockResolvedValue({
      subject_type: 'spec',
      subject_id: baseSpec.id,
      edition: 1,
      subject_status: 'draft',
      visible_sections: [
        'spec_validation',
        'requirement_lint',
        'curated_checklist',
        'policy_compliance',
      ],
      cycle_state: 'pending',
      current_result: null,
      previous_result_count: 0,
      previous_results: [],
      submission_fence: {
        expected_validation_edition: 1,
        expected_subject_version: 4,
        expected_head_revision: 0,
      },
      checks: [
        { result_type: 'curated_checklist', status: 'not_started', summary: 'Not started' },
        { result_type: 'requirement_lint', status: 'not_started', summary: 'Not started' },
        { result_type: 'policy_compliance', status: 'not_started', summary: 'Not started' },
      ],
      remaining_actions: [],
    });
    apiMock.getValidationTechnicalAudit.mockResolvedValue(null);
    apiMock.runSpecValidation.mockResolvedValue({
      state: 'draft', revision: 94,
      validation_report: {
        status: 'needs_input', edition: 1, spec_revision: baseSpec.version,
        planning_manifest: {
          board_id: baseSpec.board_id, spec_id: baseSpec.id, edition: 1, spec_version: baseSpec.version,
          subject_incarnation: 'subject', subject_revision: 2, authority_incarnation: 'board', authority_revision: 3,
        },
        checks: [{ key: 'curated_checklist', state: 'ready', mode: 'advisory',
          native_result: 'checklist_advisory', reason_codes: [] }],
        pending: [], total_pending: 0,
        assessment_required: false, decomposition_required: false, review_required: true, checklist_items: [],
      },
    });
    apiMock.listSpecEvaluations.mockResolvedValue({ current_edition: 1, active_count: 0, previous_count: 0, evaluations: [] });
    apiMock.getCurrentSpecValidation.mockResolvedValue({
      spec_id: baseSpec.id,
      edition: 1,
      lifecycle_state: 'pending',
      current_validation: null,
      previous_count: 0,
    });
    apiMock.listSprints.mockResolvedValue([]);
    apiMock.getArchitectureCandidates.mockResolvedValue({
      contract_version: 'architecture-candidates/v1',
      board_id: baseSpec.board_id, spec_id: baseSpec.id,
      spec_version: baseSpec.version, spec_edition: baseSpec.edition,
      source_complete: true, population_state: 'complete', total: 0,
      total_variants: 0, offset: 0, limit: 25, has_more: false,
      profile: 'summary', candidates: [], issues: [], issue_counts: {}, issues_truncated: false,
    });
  });

  it('refreshes the open validation workspace after an external revision without changing tabs', async () => {
    renderSpec('approved');
    await screen.findByText(baseSpec.title);
    expect(workspaceWatch.options?.boardId).toBeUndefined();
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    await screen.findByTestId('spec-validation-current');
    expect(workspaceWatch.options?.boardId).toBe(baseSpec.board_id);
    const before = apiMock.runSpecValidation.mock.calls.length;
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValue({
      ...result,
      validation_report: { ...result.validation_report, spec_revision: baseSpec.version + 1 },
    });
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, status: 'approved', version: baseSpec.version + 1, title: 'Updated through MCP' });
    await act(async () => { await workspaceWatch.options!.onChange({ subjects: [{ subject_type: 'spec', subject_id: baseSpec.id }], authorityChanged: false, initial: false }); });
    await screen.findByText('Updated through MCP');
    expect(screen.getByRole('tab', { name: 'Validation' })).toHaveAttribute('aria-selected', 'true');
    await waitFor(() => expect(apiMock.runSpecValidation.mock.calls.length).toBeGreaterThan(before));
    await screen.findByText('No qualitative assessment has been submitted for this Spec edition.');
    expect(apiMock.getValidationCycle).not.toHaveBeenCalled();
    expect(apiMock.getAllowedTransitions).toHaveBeenLastCalledWith(baseSpec.board_id, { entity_type: 'spec', entity_id: baseSpec.id });
  });

  it('removes the Spec and pending editors when the revision endpoint denies access', async () => {
    const onClose = vi.fn();
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, status: 'approved' });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={onClose} onChanged={vi.fn()} />);
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    act(() => workspaceWatch.options!.onAccessLost());
    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.queryByText(baseSpec.title)).not.toBeInTheDocument();
  });

  it('conceals protected content during authority refresh and preserves an authorized review draft', async () => {
    let resolve!: (value: unknown) => void;
    permissionMock.refresh.mockImplementationOnce(() => new Promise(done => { resolve = done; }));
    apiMock.getAllowedTransitions.mockResolvedValue({ allowed_transitions: [{
      to_status: 'validated', label: 'Validated', gate: 'spec_validation', blocked_reason: null,
      policy_compliance: false, reason_codes: [], preconditions: [], capabilities: ['validate'], effects: ['status_changed'],
    }] });
    renderSpec('approved');
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Validate Spec' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Add finding' }));
    const input = await screen.findByLabelText('Problem');
    fireEvent.change(input, { target: { value: 'An authored review that must survive reauthorization.' } });
    let update!: Promise<void>;
    act(() => { update = Promise.resolve(workspaceWatch.options!.onChange({ subjects: [], authorityChanged: true, initial: false })); });
    expect(input).not.toBeVisible();
    expect(screen.getByText(/^Rechecking Board access/)).toHaveAttribute('role', 'status');
    await act(async () => {
      resolve({ board_id: baseSpec.board_id, flags: { spec: { entity: { read: true } } } });
      await update;
    });
    expect(screen.getByLabelText('Problem')).toHaveValue('An authored review that must survive reauthorization.');
    expect(screen.getByLabelText('Problem')).toBeVisible();
  });

  it('removes the workspace when reverified authority denies Spec reading', async () => {
    const onClose = vi.fn();
    permissionMock.refresh.mockResolvedValueOnce({ board_id: baseSpec.board_id, flags: { spec: { entity: { read: false } } } });
    apiMock.getSpec.mockResolvedValue({ ...baseSpec, status: 'approved' });
    render(<SpecModal specId={baseSpec.id} boardId={baseSpec.board_id} onClose={onClose} onChanged={vi.fn()} />);
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    await act(async () => { await workspaceWatch.options!.onChange({ subjects: [], authorityChanged: true, initial: false }); });
    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.queryByText(baseSpec.title)).not.toBeInTheDocument();
  });

  it('loads one candidate classification population only when Integration opens', async () => {
    apiMock.getArchitectureClassifications.mockRejectedValue(new Error('Isolated transport error'));
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    expect(apiMock.getArchitectureClassifications).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Integration' }));
    await screen.findByText('Classification review could not be loaded. Its completeness is unknown.');
    expect(apiMock.getArchitectureCandidates).not.toHaveBeenCalled();
    expect(apiMock.getArchitectureClassifications).toHaveBeenCalledExactlyOnceWith(
      baseSpec.board_id, baseSpec.id, expect.any(AbortSignal), { offset: 0, limit: 25 },
    );
  });

  it('offers the execution plan to a reader with access to its inputs without exposing qualitative scores', async () => {
    permissionMock.allowAll = false;
    permissionMock.allowed = new Set(['spec.entity.read', 'card.entity.read', 'spec.tests.read', 'spec.rules.read',
      'spec.contracts.read', 'spec.integration_requirements.read', 'spec.observability_requirements.read']);
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    expect(apiMock.listSpecEvaluations).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    await screen.findByRole('tab', { name: 'Task decomposition' });
    expect(screen.queryByRole('tab', { name: 'Spec Validation' })).not.toBeInTheDocument();
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
  });

  it('keeps decomposition lazy inside Validation instead of restoring the isolated evaluations panel', async () => {
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    await screen.findByTestId('spec-validation-current');
    expect(screen.queryByRole('region', { name: 'Decomposition evaluations' })).not.toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Task decomposition' })).toBeInTheDocument();
    expect(apiMock.listSpecEvaluations).not.toHaveBeenCalled();
  });

  it.each(['review', 'approved', 'validated', 'in_progress', 'done'] as SpecStatus[])(
    'keeps classification authoring unavailable in %s while retaining review', async status => {
      renderSpec(status);
      await screen.findByText(baseSpec.title);
      fireEvent.click(screen.getByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Integration' }));
      expect(screen.getByText(/Classification authoring requires an unarchived Draft Spec/)).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Save queued classifications' })).not.toBeInTheDocument();
    },
  );

  it.each(['spec.entity.edit_fields', 'spec.interact_in.draft'])(
    'keeps Draft classification read-only when %s is missing', async missing => {
      permissionMock.allowAll = false;
      permissionMock.allowed = new Set(['spec.entity.read', 'spec.architecture.read', 'spec.integration_requirements.read', 'spec.entity.edit_fields', 'spec.interact_in.draft'].filter(flag => flag !== missing));
      renderSpec('draft');
      await screen.findByText(baseSpec.title);
      fireEvent.click(screen.getByRole('tab', { name: 'Requirements & Decisions' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Integration' }));
      expect(screen.queryByRole('button', { name: 'Save queued classifications' })).not.toBeInTheDocument();
      expect(screen.getByText(/Classification authoring requires an unarchived Draft Spec/)).toBeInTheDocument();
    },
  );

  it.each(['spec.entity.read', 'spec.architecture.read', 'spec.integration_requirements.read'])(
    'does not load architecture candidates when %s is missing', async (missing) => {
      permissionMock.allowAll = false;
      permissionMock.allowed = new Set([
        'spec.entity.read', 'spec.architecture.read', 'spec.integration_requirements.read',
      ].filter(permission => permission !== missing));
      renderSpec('draft');
      await screen.findByText(baseSpec.title);
      fireEvent.click(screen.getByRole('tab', { name: 'Requirements & Decisions' }));
      const irTab = screen.queryByRole('tab', { name: 'Integration' });
      if (missing === 'spec.integration_requirements.read') {
        expect(irTab).not.toBeInTheDocument();
      } else {
        fireEvent.click(irTab!);
        expect(screen.getByText('Spec, architecture and IR read permissions are required.')).toBeInTheDocument();
      }
      expect(apiMock.getArchitectureCandidates).not.toHaveBeenCalled();
      expect(apiMock.getArchitectureClassifications).not.toHaveBeenCalled();
    },
  );

  it.each([
    ['draft', true],
    ['review', true],
    ['approved', true],
    ['validated', true],
    ['in_progress', true],
    ['done', true],
    ['cancelled', true],
  ] satisfies [SpecStatus, boolean][])(
    'shows the Validation tab for status %s: %s',
    async (status, visible) => {
      renderSpec(status);

      await screen.findByText(baseSpec.title);
      const validationTab = screen.queryByRole('tab', {
        name: 'Validation',
      });

      if (visible) {
        expect(validationTab).toBeInTheDocument();
      } else {
        expect(validationTab).not.toBeInTheDocument();
      }
    },
  );

  it('presents a single validation report with ordered supporting subtabs', async () => {
    renderSpec('approved');

    await screen.findByText(baseSpec.title);
    fireEvent.click(
      screen.getByRole('tab', { name: 'Validation' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));

    expect(screen.getByTestId('spec-validation-workspace')).toBeInTheDocument();
    expect(screen.getByTestId('spec-validation-current')).toBeInTheDocument();
    expect(within(screen.getByRole('tablist', {
      name: 'Spec validation sections',
    })).getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'Spec Validation',
      'Task decomposition',
      'Checklist',
    ]);
    expect(screen.queryByTestId('spec-validation-previous-toggle')).not.toBeInTheDocument();
    expect(screen.queryByTestId('checklist-panel')).not.toBeInTheDocument();
    expect(await screen.findByText('No qualitative assessment has been submitted for this Spec edition.')).toBeVisible();

    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));
    expect(await screen.findByText('The Board makes this checklist optional. No checklist was submitted for this edition.')).toBeVisible();
    expect(screen.queryByTestId('checklist-panel')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Spec Validation' }));
    expect(screen.getByText('No qualitative assessment has been submitted for this Spec edition.')).toBeVisible();
  });

  it('hides Validation when neither subtab can be read', async () => {
    permissionMock.allowAll = false;
    renderSpec('approved');

    await screen.findByText(baseSpec.title);

    expect(
      screen.queryByRole('tab', { name: 'Validation' }),
    ).not.toBeInTheDocument();
  });

  it('requires an evaluation permission to open Validation', async () => {
    permissionMock.allowAll = false;
    permissionMock.allowed = new Set(['guidelines.assessments.read']);
    renderSpec('draft');

    await screen.findByText(baseSpec.title);

    expect(screen.queryByRole('tab', { name: 'Validation' })).not.toBeInTheDocument();
  });

  it('keeps the report available while transition authority loading fails', async () => {
    apiMock.getAllowedTransitions.mockRejectedValue(
      new Error('transition authority unavailable'),
    );

    renderSpec('approved');

    await screen.findByText(baseSpec.title);
    expect(
      screen.getByRole('button', { name: 'Validate Spec' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Draft' }),
    ).not.toBeInTheDocument();
  });

  it.each(['review', 'approved'] as const)(
    'offers the validation form for the canonical Spec Validation gate blocker in %s', async (status) => {
    boardSettingsMock.requireSpecValidation = false;
    const gateReason = status === 'review'
      ? 'spec_validation_gate_required'
      : 'spec_validation_required';
    apiMock.getAllowedTransitions.mockResolvedValue({
      board_id: 'board-1',
      entity_type: 'spec',
      entity_id: baseSpec.id,
      current_status: status,
      source: 'core_sdlc_registry_v1',
      allowed_transitions: [
        {
          to_status: 'validated',
          label: 'Validated',
          gate: 'spec_validation',
          blocked_reason: (
            `${gateReason}: submit the Spec Validation Gate.`
          ),
          blocked_facts: null,
          preconditions: ['spec_validation_ready'],
          capabilities: ['validate'],
          effects: ['status_changed'],
          reason_codes: [
            'spec_validation_required',
            'spec_checklist_gate_required',
            'transition_not_allowed',
          ],
          policy_compliance: true,
          policy_compliance_decision: {
            ...blockedPolicyDecision(),
            state: 'policy_compliance_ready',
            allowed: true,
            reason_codes: ['policy_compliance_ready'],
            currentness: 'current',
          },
        },
      ],
    });
    renderSpec(status);

    await screen.findByText(baseSpec.title);
    fireEvent.click(
      await screen.findByRole('button', { name: 'Validate Spec' }),
    );

    expect(
      await screen.findByRole('heading', { name: 'Spec Validation' }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(apiMock.runSpecValidation).toHaveBeenCalledWith(baseSpec.id, { request_id: expect.any(String) });
    });
    expect(apiMock.getSpecChecklistState).not.toHaveBeenCalled();
  });

  it('shows other blockers in the same validation report', async () => {
    apiMock.getAllowedTransitions.mockResolvedValue({
      board_id: 'board-1',
      entity_type: 'spec',
      entity_id: baseSpec.id,
      current_status: 'approved',
      source: 'core_sdlc_registry_v1',
      allowed_transitions: [
        {
          to_status: 'validated',
          label: 'Validated',
          gate: 'spec_validation',
          blocked_reason: 'test_coverage_required: link every AC to a scenario.',
          blocked_facts: null,
          preconditions: ['spec_validation_ready'],
          capabilities: ['validate'],
          effects: ['status_changed'],
          reason_codes: [
            'spec_validation_required',
            'spec_checklist_gate_required',
            'transition_not_allowed',
          ],
          policy_compliance: true,
          policy_compliance_decision: {
            ...blockedPolicyDecision(),
            state: 'policy_compliance_ready',
            allowed: true,
            reason_codes: ['policy_compliance_ready'],
            currentness: 'current',
          },
        },
      ],
    });
    renderSpec('approved');

    await screen.findByText(baseSpec.title);

    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValueOnce({
      ...result,
      validation_report: {
        ...result.validation_report,
        status: 'blocked',
        checks: [{ key: 'acceptance_coverage', state: 'blocked', message: 'Add a scenario for the required acceptance criterion.' }],
      },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Validate Spec' }));
    expect(await screen.findByText('Add a scenario for the required acceptance criterion.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Conclude planning validation' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Add finding' }));
    fireEvent.change(screen.getByLabelText('Problem'), { target: { value: 'The scenario does not check the visible result.' } });
    fireEvent.change(screen.getByLabelText('Correction'), { target: { value: 'Check the expected result after opening the record.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save review' }));
    await waitFor(() => expect(apiMock.runSpecValidation).toHaveBeenCalledWith(baseSpec.id, expect.objectContaining({
      expected_revision: result.revision,
      validation: expect.objectContaining({
        findings: [{ severity: 'blocking', detail: 'The scenario does not check the visible result.',
          remediation: 'Check the expected result after opening the record.' }],
      }),
    })));
  });

  it('collects the six qualitative dimensions in the unified validation submission', async () => {
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValue({
      ...result,
      validation_report: {
        ...result.validation_report, assessment_required: true, review_required: true,
        qualitative_review: {
          dimensions: null, current: false, failing_dimensions: [],
          thresholds: { confidence: 70, clarity: 80, assertiveness: 80, decidability: 80, completeness: 80, ambiguity: 30 },
        },
      },
    });
    renderSpec('approved');
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('button', { name: 'Validate Spec' }));
    const section = await screen.findByRole('region', { name: 'Qualitative assessment' });
    expect(screen.getByRole('button', { name: 'Save review' })).toBeDisabled();
    for (const label of ['Confidence', 'Clarity', 'Assertiveness', 'Decidability', 'Planning completeness', 'Ambiguity']) {
      fireEvent.change(within(section).getByLabelText(`${label} assessment score`),
        { target: { value: label === 'Ambiguity' ? '10' : '90' } });
      fireEvent.change(within(section).getByLabelText(`${label} assessment justification`),
        { target: { value: 'The recorded scenario verifies the promised behavior.' } });
    }
    const submit = screen.getByRole('button', { name: /Conclude planning validation|Save review/ });
    expect(submit).toBeEnabled();
    fireEvent.click(submit);
    await waitFor(() => expect(apiMock.runSpecValidation).toHaveBeenCalledWith(baseSpec.id, expect.objectContaining({
      expected_revision: result.revision,
      validation: expect.objectContaining({
        findings: [],
        qualitative_assessment: expect.objectContaining({
          decidability: expect.objectContaining({ score: 90 }),
          completeness: expect.objectContaining({ score: 90 }),
          ambiguity: expect.objectContaining({ score: 10 }),
        }),
      }),
    })));
  });

  it('shows the result up front and keeps the recorded scores in Details', async () => {
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValue({
      ...result, state: 'validated',
      validation_report: {
        ...result.validation_report, status: 'ready', review_required: false,
        qualitative_review: {
          current: true, failing_dimensions: [],
          outcome: 'pass',
          dimension_results: [{ dimension: 'ambiguity', outcome: 'pass', score: 7, threshold: 7, comparison: 'maximum',
            reason: 'The score of 7/100 meets the maximum of 7.',
            justification: 'Only one expected rotation outcome is described.', remediation: null }],
          thresholds: { confidence: 90, clarity: 85, assertiveness: 90, decidability: 90, completeness: 95, ambiguity: 7 },
          dimensions: {
            confidence: { score: 95, justification: 'The reviewed scenarios and Tasks cover the requirements.' },
            clarity: { score: 91, justification: 'The intended movement and rotation are explicit.' },
            assertiveness: { score: 90, justification: 'The expected position can be checked directly.' },
            decidability: { score: 94, justification: 'The decision defines how to handle collisions.' },
            completeness: { score: 96, justification: 'Every requirement has an implementing Task and a scenario.' },
            ambiguity: { score: 7, justification: 'Only one expected rotation outcome is described.' },
          },
        },
        review_findings: [{ severity: 'advisory', detail: 'Check whether the can stops moving.',
          remediation: 'Assert the position after trying to rotate it.' }],
        checks: [
          { key: 'spec_review', state: 'ready', mode: 'blocking', native_result: 'review_recorded' },
          { key: 'curated_checklist', state: 'ready', mode: 'off', native_result: 'checklist_not_configured' },
          { key: 'execution_plan', state: 'ready', mode: 'blocking', message: 'The execution plan is complete.' },
        ],
        review_scope: {
          obligations: [{ source_ref: { type: 'acceptance_criterion', id: 'ac-1' }, task_ids: ['task-1'], criterion_ids: ['ac-1'] }],
          scenarios: [{ id: 'scenario-1', method: 'automated_test', task_ids: ['task-1'], criterion_ids: ['ac-1'] }],
          truncated: false,
        },
        requirement_lint: {
          evaluated_rule_count: 122, finding_count: 1,
          actionable_findings: [],
          findings: [{ source_id: 'ac-1', rule: 'condition_missing', message: 'The criterion needs a condition.',
            remediation: 'Name the trigger.' }],
        },
        remaining_work: [], remaining_work_count: 0,
      },
    });
    renderSpec('validated', {
      cards: [{ id: 'task-1', title: 'Implement rotation', status: 'not_started', priority: 'medium', assignee_id: null }],
    });
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    const report = await screen.findByRole('region', { name: 'Validation report' });
    expect(await within(report).findByText('Spec validated')).toBeVisible();
    expect(within(report).getByText('The required validation checks are satisfied.')).toBeVisible();
    expect(within(report).queryByRole('region', { name: 'Recorded qualitative assessment' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Details' }));
    const details = within(screen.getByRole('tabpanel', { name: 'Spec Validation' }));
    const assessment = details.getByRole('region', { name: 'Recorded qualitative assessment' });
    expect(within(assessment).getAllByRole('img')).toHaveLength(6);
    expect(within(assessment).getByRole('img', { name: 'Planning completeness score 96 out of 100, Minimum 95' })).toBeVisible();
    expect(within(assessment).getByRole('img', { name: 'Ambiguity score 7 out of 100, Maximum 7' })).toHaveClass('border-emerald-400');
    expect(within(assessment).getByText(/The score of 7\/100 meets the maximum of 7/)).toBeVisible();
    expect(within(assessment).getByText('Every requirement has an implementing Task and a scenario.')).toBeVisible();
    expect(details.getByText('Assert the position after trying to rotate it.')).toBeVisible();
    expect(screen.queryByRole('tab', { name: 'Requirement lint' })).not.toBeInTheDocument();
    expect(screen.queryByText('The criterion needs a condition.')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Task decomposition' }));
    const plan = within(screen.getByRole('region', { name: 'Execution plan' }));
    expect(plan.getByText('The execution plan is complete.')).toBeVisible();
    expect(plan.getByText('Linked Tasks').nextElementSibling).toHaveTextContent('1');
    expect(plan.getByText('Obligations', { selector: 'dt' }).nextElementSibling).toHaveTextContent('1');
    expect(plan.getByText('Test scenarios', { selector: 'dt' }).nextElementSibling).toHaveTextContent('1');
    expect(plan.getByText('Implement rotation')).toBeVisible();
    expect(apiMock.listSpecEvaluations).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));
    expect(await screen.findByText('Checklist is not required for this Spec edition.')).toBeVisible();
    expect(screen.queryByTestId('checklist-panel')).not.toBeInTheDocument();

  });

  it('checks pending work from Validation and opens the exact repair area', async () => {
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValueOnce({
      ...result,
      validation_report: {
        ...result.validation_report,
        status: 'blocked',
        remaining_work_count: 2,
        remaining_work: [
          { id: 'fr-1', check: 'execution_plan', kind: 'repair', action: 'link_requirement_verification_path',
            source_ref: { type: 'functional_requirement', id: 'fr-1' }, source_label: 'Retain search results',
            title: 'Link a criterion for the required verification profile', instruction: 'Required profiles: functional.',
            reason_codes: ['verification_path_missing'], fields: ['patch.requirement_links'],
            tool: 'pulse_criterion_save', required_profiles: ['functional'] },
          { id: 'curated_checklist', check: 'curated_checklist', kind: 'configuration', action: 'configure_board_checklist',
            source_ref: { type: 'spec', id: baseSpec.id }, source_label: null, title: 'Board checklist',
            instruction: 'A Board administrator must configure the checklist.', reason_codes: ['checklist_validation_binding_snapshot_missing'],
            fields: [], tool: null, required_profiles: [] },
        ],
        checks: [{ key: 'test_card_coverage', state: 'ready', mode: 'off', applicable: true, reason_codes: ['disabled_by_board_policy'] }],
      },
    });
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    expect(await screen.findByText('2 pending validation items')).toBeVisible();
    expect(within(screen.getByRole('region', { name: 'Fix in the Spec' })).getByText('Retain search results')).toBeVisible();
    expect(within(screen.getByRole('region', { name: 'Board administrator' })).getByText('Board checklist')).toBeVisible();
    fireEvent.click(screen.getByText('All validation checks and policy'));
    expect(screen.getByText('Disabled by policy')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Open affected item' }));
    expect(screen.getByRole('tab', { name: 'AC' })).toHaveAttribute('aria-selected', 'true');
  });

  it('reports a failed assessment without opening the score details', async () => {
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValue({
      ...result,
      validation_report: {
        ...result.validation_report, status: 'needs_input', remaining_work_count: 1,
        checks: [{ key: 'qualitative_assessment', state: 'blocked', mode: 'blocking', native_result: 'failed' }],
      },
    });
    renderSpec('draft');
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));

    expect(await screen.findByText('Spec validation failed')).toBeVisible();
    expect(screen.getByText('The assessment fell short of the Board’s score thresholds. See Spec Validation in Details.')).toBeVisible();
    expect(screen.getByText('1 pending validation item')).toBeVisible();
  });

  it('preserves the validation report and recovery on a blocked policy edge', async () => {
    apiMock.getAllowedTransitions.mockResolvedValue({
      board_id: 'board-1',
      entity_type: 'spec',
      entity_id: baseSpec.id,
      current_status: 'approved',
      source: 'core_sdlc_registry_v1',
      allowed_transitions: [
        {
          to_status: 'validated',
          label: 'Validated',
          gate: 'spec_validation',
          policy_compliance: true,
          policy_compliance_decision: blockedPolicyDecision(),
        },
        {
          to_status: 'draft',
          label: 'Draft',
          gate: 'reopen',
          policy_compliance: false,
          policy_compliance_decision: null,
        },
      ],
    });
    renderSpec('approved');

    await screen.findByText(baseSpec.title);

    expect(
      screen.getByRole('button', { name: 'Validate Spec' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Draft' }),
    ).toBeInTheDocument();
  });

  it('shows unified review in Draft for a validation-only preset', async () => {
    permissionMock.allowAll = false;
    permissionMock.allowed = new Set(['spec.validation.read']);
    renderSpec('draft');

    await screen.findByText(baseSpec.title);
    fireEvent.click(
      screen.getByRole('tab', { name: 'Validation' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));

    expect(screen.queryByRole('tab', { name: 'Checklist' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Requirement lint' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Policy Compliance' })).not.toBeInTheDocument();
    expect(screen.getByTestId('spec-validation-current')).toBeInTheDocument();
    expect(await screen.findByText('No qualitative assessment has been submitted for this Spec edition.')).toBeVisible();
    expect(apiMock.getCurrentSpecValidation).not.toHaveBeenCalled();
  });

  it('shows checklist policy in Draft without exposing validation results', async () => {
    permissionMock.allowAll = false;
    permissionMock.allowed = new Set(['spec.checklist.read']);
    renderSpec('draft');

    await screen.findByText(baseSpec.title);
    fireEvent.click(
      screen.getByRole('tab', { name: 'Validation' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));

    expect(screen.getByRole('tab', { name: 'Checklist' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    expect(screen.queryByTestId('spec-validation-current')).not.toBeInTheDocument();
    expect(screen.queryByTestId('spec-validation-previous-toggle')).not.toBeInTheDocument();
    expect(screen.queryByTestId('spec-validation-technical-audit-toggle'))
      .not.toBeInTheDocument();
    expect(await screen.findByText('The Board makes this checklist optional. No checklist was submitted for this edition.')).toBeVisible();
  });

  it('shows the current checklist result read-only after validation', async () => {
    const result = await apiMock.runSpecValidation.getMockImplementation()!();
    apiMock.runSpecValidation.mockResolvedValue({
      ...result, state: 'validated',
      validation_report: {
        ...result.validation_report,
        checks: [{ key: 'curated_checklist', state: 'ready', mode: 'blocking',
          native_result: 'checklist_satisfied', result_ids: ['checklist-1'] }],
      },
    });
    renderSpec('validated');

    await screen.findByText(baseSpec.title);
    fireEvent.click(
      screen.getByRole('tab', { name: 'Validation' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Details' }));

    fireEvent.click(screen.getByRole('tab', { name: 'Checklist' }));

    expect(await screen.findByText('The required checklist is complete.')).toBeVisible();
    expect(await screen.findByTestId('checklist-panel')).toHaveAttribute(
      'data-can-execute',
      'false',
    );
    expect(screen.getByTestId('checklist-panel')).toHaveAttribute(
      'data-validation-stage-active',
      'false',
    );
    expect(screen.getByTestId('checklist-panel')).toHaveAttribute(
      'data-show-history',
      'false',
    );
  });
});
