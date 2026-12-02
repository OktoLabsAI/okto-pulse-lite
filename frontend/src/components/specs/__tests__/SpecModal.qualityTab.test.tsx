import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Spec, SpecActionableLintFinding } from '@/types';

import { SpecModal } from '../SpecModal';

vi.mock('@/hooks/useWorkspaceRevisions', () => ({ useWorkspaceRevisions: () => 'current' }));

const apiMock = vi.hoisted(() => ({
  getSpec: vi.fn(),
  getAllowedTransitions: vi.fn(),
  runSpecValidation: vi.fn(),
  listSprints: vi.fn(),
}));
const permissionMock = vi.hoisted(() => ({
  allowed: new Set<string>(),
}));
const coveragePanelSpy = vi.hoisted(() => vi.fn());
vi.mock('../SpecCoveragePanel', () => ({
  SpecCoveragePanel: (props: { canCorrect: string[] }) => {
    coveragePanelSpy(props);
    return <div data-testid="spec-coverage-panel" />;
  },
}));

vi.mock('@/services/api', () => ({
  useDashboardApi: () => apiMock,
}));

vi.mock('@/store/dashboard', () => ({
  useCurrentBoard: () => ({
    id: 'board-1',
    owner_id: null,
    agents: [],
    settings: { require_spec_validation: true },
  }),
}));

vi.mock('@/hooks/usePermissions', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/hooks/usePermissions')>();
  return {
    ...actual,
    usePermissions: () => ({
      preset: null,
      isLoading: false,
      error: null,
      has: (permission: string) =>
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

vi.mock('@/components/shared/ValidationGateOverride', () => ({
  ValidationGateOverride: () => <div />,
}));

vi.mock('@/components/shared/EditableField', () => ({
  EditableField: () => <div />,
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const baseSpec: Spec = {
  execution_contract: { contract_version: 'spec-execution-contract/v1', board_id: 'board-1',
    spec_id: 'spec-quality-tab', adopted_in_edition: 1, actor_id: 'author', origin: 'new_spec' },
  id: 'spec-quality-tab',
  board_id: 'board-1',
  ideation_id: null,
  refinement_id: null,
  title: 'Spec quality integration',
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
  architecture_designs: [],
  skip_test_coverage: false,
  skip_code_evidence_coverage: false,
  status: 'review',
  edition: 1,
  version: 9,
  assignee_id: null,
  created_by: 'user-1',
  created_at: '2026-07-28T10:00:00Z',
  updated_at: '2026-07-28T10:00:00Z',
  labels: [],
  cards: [],
  knowledge_bases: [],
  qa_items: [],
};

function renderSpec(
  overrides: Partial<Spec> = {},
  onChanged = vi.fn(),
) {
  const spec = { ...baseSpec, ...overrides };
  apiMock.getSpec.mockResolvedValue(spec);

  return {
    ...render(
      <SpecModal
        specId={spec.id}
        boardId={spec.board_id}
        onClose={vi.fn()}
        onChanged={onChanged}
      />,
    ),
    onChanged,
    spec,
  };
}

describe('SpecModal Requirement lint in Validation', () => {
  const coverageFlags = ['board.read', 'spec.entity.read', 'card.entity.read', 'spec.tests.read',
    'spec.integration_requirements.read', 'spec.observability_requirements.read'];
  let actionableFindings: SpecActionableLintFinding[];

  it('mounts coverage only after selecting the contextual tab', async () => {
    permissionMock.allowed = new Set(coverageFlags);
    renderSpec();
    await screen.findByText(baseSpec.title);
    expect(coveragePanelSpy).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('tab', { name: 'Coverage' }));
    expect(screen.getByTestId('spec-coverage-panel')).toBeInTheDocument();
    expect(coveragePanelSpy.mock.calls.at(-1)?.[0]).toMatchObject({ boardId: 'board-1', specId: baseSpec.id });
  });

  it.each(['spec.integration_requirements.read', 'spec.observability_requirements.read'])('hides coverage without %s', async flag => {
    permissionMock.allowed = new Set(coverageFlags.filter(value => value !== flag));
    renderSpec();
    await screen.findByText(baseSpec.title);
    expect(screen.queryByRole('tab', { name: 'Coverage' })).not.toBeInTheDocument();
    expect(coveragePanelSpy).not.toHaveBeenCalled();
  });

  it('does not offer link correction in a Done Spec', async () => {
    permissionMock.allowed = new Set([...coverageFlags, 'spec.tests.edit', 'spec.structured_entity.business_rule.update']);
    renderSpec({ status: 'done' });
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Coverage' }));
    expect(coveragePanelSpy.mock.calls.at(-1)?.[0].canCorrect).toEqual([]);
  });
  beforeEach(() => {
    vi.clearAllMocks();
    permissionMock.allowed = new Set();
    actionableFindings = [];
    apiMock.getAllowedTransitions.mockResolvedValue({
      allowed_transitions: [],
    });
    apiMock.runSpecValidation.mockImplementation(async () => {
      const spec = await apiMock.getSpec();
      return {
        state: spec.status,
        validation_report: {
          status: 'ready', edition: spec.edition, spec_revision: spec.version, checks: [],
          requirement_lint: permissionMock.allowed.has('spec.quality.read') ? {
            evaluated_rule_count: 140, finding_count: 1 + actionableFindings.length,
            findings: [{ source_id: 'ac-1', rule: 'ac_condition_missing', message: 'Heuristic about wording', remediation: 'Name the trigger.' }],
            actionable_findings: actionableFindings,
          } : undefined,
        },
      };
    });
    apiMock.listSprints.mockResolvedValue([]);
  });

  it.each([
    {
      permissions: [] as string[],
      validationVisible: false,
      caseName: 'without quality read permission',
    },
    {
      permissions: ['spec.validation.read'],
      validationVisible: true,
      caseName: 'with only the neighboring validation permission',
    },
    {
      permissions: ['spec.quality.read'],
      validationVisible: true,
      caseName: 'with quality read permission',
    },
  ])(
    'hides lint with only wording heuristics $caseName',
    async ({ permissions, validationVisible }) => {
      permissionMock.allowed = new Set(permissions);
      renderSpec();

      await screen.findByText(baseSpec.title);
      expect(screen.queryByRole('tab', {
        name: 'Quality',
      })).not.toBeInTheDocument();
      const validationTab = screen.queryByRole('tab', {
        name: 'Validation',
      });

      if (!validationVisible) {
        expect(validationTab).not.toBeInTheDocument();
        expect(
          screen.queryByRole('region', { name: 'Requirement lint results' }),
        ).not.toBeInTheDocument();
        return;
      }

      expect(validationTab).toBeInTheDocument();
      fireEvent.click(validationTab!);
      await screen.findByText('Ready to validate');
      const details = screen.queryByRole('button', { name: 'Details' });
      if (details) fireEvent.click(details);
      expect(screen.queryByRole('tab', { name: /Requirement lint/ })).not.toBeInTheDocument();
      expect(screen.queryByText('Heuristic about wording')).not.toBeInTheDocument();
    },
  );

  it.each([
    {
      status: 'review' as const,
      version: 9,
      archived: undefined,
    },
    {
      status: 'done' as const,
      version: 12,
      archived: true,
    },
  ])(
    'keeps the automatic lint results readable in $status',
    async ({ status, version, archived }) => {
      permissionMock.allowed = new Set(['spec.quality.read']);
      actionableFindings = [{
        source_ref: { type: 'functional_requirement', id: 'fr-1' },
        title: 'Placeholder marker remains',
        remediation: 'Replace the marker with a concrete requirement.',
      }];
      const onChanged = vi.fn();
      const { spec } = renderSpec(
        { status, version, archived },
        onChanged,
      );

      await screen.findByText(spec.title);
      fireEvent.click(
        screen.getByRole('tab', { name: 'Validation' }),
      );
      fireEvent.click(await screen.findByRole('button', { name: 'Details' }));
      expect(await screen.findByText('Review recommended')).toBeVisible();
      expect(screen.getByText('Replace the marker with a concrete requirement.')).toBeVisible();
      expect(screen.getByText('Review these suggested corrections. They are optional for validation.')).toBeVisible();
      expect(screen.queryByText('Heuristic about wording')).not.toBeInTheDocument();
      expect(apiMock.runSpecValidation).toHaveBeenCalledWith(spec.id, { request_id: expect.any(String) }, expect.any(AbortSignal));
      expect(onChanged).not.toHaveBeenCalled();
    },
  );

  it('paginates suggested fixes and opens the requirement on the second page', async () => {
    permissionMock.allowed = new Set(['spec.quality.read']);
    actionableFindings = Array.from({ length: 26 }, (_, index) => ({
      source_ref: { type: 'functional_requirement', id: `fr-${index + 1}` },
      title: `Placeholder in requirement ${index + 1}`,
      remediation: 'Replace the marker with the expected behavior.',
    }));
    renderSpec({ status: 'draft' });
    await screen.findByText(baseSpec.title);
    fireEvent.click(screen.getByRole('tab', { name: 'Validation' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Details' }));

    const results = within(await screen.findByRole('region', { name: 'Requirement lint results' }));
    expect(results.getAllByRole('listitem')).toHaveLength(25);
    expect(results.queryByText('Placeholder in requirement 26')).not.toBeInTheDocument();
    fireEvent.click(results.getByRole('button', { name: 'Next page' }));
    expect(results.getAllByRole('listitem')).toHaveLength(1);
    expect(results.getByText('Placeholder in requirement 26')).toBeVisible();
    expect(results.queryByText('Heuristic about wording')).not.toBeInTheDocument();
    fireEvent.click(results.getByRole('button', { name: 'Open requirement' }));
    expect(screen.getByRole('tab', { name: 'Functional' })).toHaveAttribute('aria-selected', 'true');
  });
});
