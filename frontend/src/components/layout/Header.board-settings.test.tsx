import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { Header } from './Header';
import { AgentsModal } from './AgentsModal';
import { Sidebar } from './Sidebar';
import { openContextualHelp } from '@/components/help';
import type { Board, BoardSettings, CodeTraceabilitySettings } from '@/types';

const apiMock = vi.hoisted(() => ({
  updateBoard: vi.fn(),
  getBoardGuidelines: vi.fn(),
  getActiveDefaultBoardConfig: vi.fn(),
  listDefaultBoardConfigVersions: vi.fn(),
  getBoardDefaultConfigDiff: vi.fn(),
  listDefaultGuidelineCandidates: vi.fn(),
  createDefaultBoardConfigVersion: vi.fn(),
  activateDefaultBoardConfigVersion: vi.fn(),
  deactivateDefaultBoardConfigVersion: vi.fn(),
  updateDefaultGuidelineRefs: vi.fn(),
  getChecklistBinding: vi.fn(),
  listChecklistTemplates: vi.fn(),
  updateChecklistBinding: vi.fn(),
  listMyAgents: vi.fn(),
  listAgentsForBoard: vi.fn(),
}));

const boardState = vi.hoisted(() => ({
  currentBoard: null as Board | null,
}));
const permissionState = vi.hoisted(() => ({
  isLoading: false,
  error: null as Error | null,
  ownerReviewRequired: false,
  allowed: new Set<string>(),
}));

const checklistBinding = {
  id: 'a'.repeat(64),
  board_id: 'board-1',
  target_type: 'spec' as const,
  phase: 'spec_validation' as const,
  mode: 'advisory' as const,
  version: 1,
  expected_revision: 1,
  digest: 'b'.repeat(64),
  template_version_id: '/specify/v1' as const,
};

const checklistTemplates = {
  total: 1,
  items: [
    {
      template_id: 'specify',
      version: '/specify/v1',
      digest: 'c'.repeat(64),
      items: Array.from({ length: 10 }, (_, index) => ({
        item_id: `item-${index}`,
        title_en: `Item ${index}`,
        title_pt: `Item ${index}`,
        description_en: 'Description',
        description_pt: 'Descrição',
        allow_na: false,
      })),
    },
  ],
};

vi.mock('@/services/api', () => ({
  useDashboardApi: () => apiMock,
}));

vi.mock('@/store/dashboard', () => ({
  useCurrentBoard: () => boardState.currentBoard,
  useBoards: () => boardState.currentBoard ? [boardState.currentBoard] : [],
  useSharedBoards: () => [],
}));

vi.mock('@/adapters', () => ({
  authAdapter: {
    useAuth: () => ({ isSignedIn: false, isLoaded: true }),
    UserButton: null,
  },
  portalAdapter: {
    ShareBoardModal: null,
  },
}));

vi.mock('@/hooks/useTheme', () => ({
  useTheme: () => ({ theme: 'light', toggle: vi.fn() }),
}));

vi.mock('@/hooks/usePermissions', () => ({
  usePermissions: () => ({
    preset: 'Custom',
    isLoading: permissionState.isLoading,
    error: permissionState.error,
    ownerReviewRequired: permissionState.ownerReviewRequired,
    has: (flag: string) => permissionState.allowed.has(flag),
  }),
}));

vi.mock('@/components/knowledge', () => ({
  KnowledgeGraphPage: () => <div>Graph content</div>,
}));

vi.mock('react-hot-toast', () => ({
  default: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

// DefaultBoardConfigPanel's Export/Import buttons pull the import-export
// service through the API context; stub the hook so this Header test does
// not need an ApiProvider.
vi.mock('@/services/import-export-api', () => ({
  useImportExportApi: () => ({
    exportGuidelines: vi.fn(),
    importGuidelines: vi.fn(),
    exportDesignSystems: vi.fn(),
    exportDesignSystem: vi.fn(),
    importDesignSystems: vi.fn(),
    exportPresets: vi.fn(),
    importPresets: vi.fn(),
    exportBoardConfig: vi.fn(),
    importBoardConfig: vi.fn(),
  }),
  importExportFilename: (kind: string) => `${kind}-00000000.json`,
  downloadJsonFile: vi.fn(),
}));

const baseSettings: BoardSettings = {
  max_scenarios_per_card: 3,
  skip_test_coverage_global: false,
  skip_rules_coverage_global: false,
  skip_trs_coverage_global: false,
  skip_code_evidence_coverage_global: false,
  skip_contract_coverage_global: false,
  skip_ir_coverage_global: false,
  skip_or_coverage_global: false,
  skip_task_requirement_link_gate_global: false,
  skip_decisions_coverage_global: false,
  skip_cognitive_consolidation: false,
  allow_agent_self_answering: false,
  require_full_context_for_critical_actions: true,
  reviewer_separation_mode: 'enforce',
  require_task_validation: true,
  min_confidence: 70,
  min_completeness: 80,
  max_drift: 50,
  require_spec_validation: true,
  min_spec_assertiveness: 80,
  max_spec_ambiguity: 30,
  require_spec_resource_task_coverage: true,
  skip_test_evidence_global: false,
  auto_derive_spec_resources_enabled: false,
  auto_derive_spec_resource_types: [],
  design_system_gate_mode: 'off',
};

function boardWith(settings: Partial<BoardSettings>): Board {
  return {
    id: 'board-1',
    name: 'Board One',
    description: null,
    owner_id: 'user-1',
    settings: { ...baseSettings, ...settings },
    created_at: '2026-05-14T00:00:00Z',
    updated_at: '2026-05-14T00:00:00Z',
    cards: [],
    agents: [],
  };
}

function codeTraceabilitySettings(
  mode: CodeTraceabilitySettings['mode'],
): CodeTraceabilitySettings {
  return {
    mode,
    evidence_attestation: 'preferred',
    target_resolution: 'advisory',
    accepted_attestor_policy: 'granular_permission',
    minimum_trust: 'single_attestation',
    preflight_freshness_seconds: 1800,
    overlap_policy: 'warn',
    observed_state_policy: 'allow_dirty_attestation',
    receipt_content: 'safe_excerpt',
  };
}

function renderOpenHeader() {
  render(<Header />);
  act(() => {
    window.dispatchEvent(new CustomEvent('okto:open-board-settings'));
  });
}

function grant(...permissions: string[]) {
  permissionState.allowed = new Set(permissions);
}

function openHeaderMenu() {
  fireEvent.click(screen.getByRole('button', { name: 'Board and application menu' }));
}

describe('Header Board settings resource automation', () => {
  beforeEach(() => {
    apiMock.updateBoard.mockReset();
    apiMock.updateBoard.mockResolvedValue({});
    apiMock.getBoardGuidelines.mockReset();
    apiMock.getBoardGuidelines.mockResolvedValue([]);
    apiMock.getActiveDefaultBoardConfig.mockReset();
    apiMock.getActiveDefaultBoardConfig.mockResolvedValue({ scope: 'global', active: null });
    apiMock.listDefaultBoardConfigVersions.mockReset();
    apiMock.listDefaultBoardConfigVersions.mockResolvedValue({ scope: 'global', active_id: null, versions: [] });
    apiMock.getBoardDefaultConfigDiff.mockReset();
    apiMock.getBoardDefaultConfigDiff.mockResolvedValue({
      board_id: 'board-1',
      snapshot_state: 'no_template_snapshot',
      applied_template_id: null,
      applied_template_version: null,
      active_template_id: null,
      active_template_version: null,
      is_outdated: false,
      fields: [],
    });
    apiMock.listDefaultGuidelineCandidates.mockReset();
    apiMock.listDefaultGuidelineCandidates.mockResolvedValue({
      scope: 'global',
      template_id: null,
      template_version: null,
      candidates: [],
    });
    apiMock.createDefaultBoardConfigVersion.mockReset();
    apiMock.activateDefaultBoardConfigVersion.mockReset();
    apiMock.deactivateDefaultBoardConfigVersion.mockReset();
    apiMock.updateDefaultGuidelineRefs.mockReset();
    apiMock.getChecklistBinding.mockReset();
    apiMock.getChecklistBinding.mockReturnValue(new Promise(() => {}));
    apiMock.listChecklistTemplates.mockReset();
    apiMock.listChecklistTemplates.mockReturnValue(new Promise(() => {}));
    apiMock.updateChecklistBinding.mockReset();
    boardState.currentBoard = boardWith({});
    permissionState.isLoading = false;
    permissionState.error = null;
    permissionState.ownerReviewRequired = false;
    grant(
      'guidelines.revisions.read',
      'guidelines.adoption.manage',
      'runtime.settings.read',
      'metrics.local.summary.read',
      'board.admin.edit',
    );
  });

  it('keeps the collapsed Board sidebar out of navigation and returns focus to its control', () => {
    const selectBoard = vi.fn();
    function BoardNavigation() {
      const [open, setOpen] = useState(true);
      return <>
        <Header sidebarOpen={open} onToggleSidebar={() => setOpen((value) => !value)} />
        <Sidebar isOpen={open} onSelectBoard={selectBoard} onCreateBoard={vi.fn()} />
      </>;
    }
    render(<BoardNavigation />);

    const toggle = screen.getByRole('button', { name: 'Hide sidebar' });
    const navigation = screen.getByRole('navigation', { name: 'Board navigation' });
    const sidebar = screen.getByRole('complementary');
    const board = within(navigation).getByRole('button', { name: 'Board One' });
    expect(toggle).toHaveAttribute('aria-controls', sidebar.id);
    expect(sidebar.id).not.toBe('');
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(sidebar).not.toHaveAttribute('inert');
    expect(board).toHaveAttribute('aria-current', 'true');

    board.focus();
    fireEvent.click(toggle);
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar).toHaveAttribute('inert');

    fireEvent.click(screen.getByRole('button', { name: 'Show sidebar' }));
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(sidebar).not.toHaveAttribute('inert');
    fireEvent.click(board);
    expect(selectBoard).toHaveBeenCalledWith('board-1');
  });

  it('reads the Bug regression policy from the current Board and patches only the edited field', async () => {
    boardState.currentBoard = boardWith({ require_test_task_for_bug: true, bug_test_gate_min_severity: 'critical' });
    renderOpenHeader();
    const severity = screen.getByRole('combobox', { name: 'Minimum Bug severity for regression coverage' });
    expect(severity).toHaveValue('critical');
    expect(apiMock.updateBoard).not.toHaveBeenCalled();

    fireEvent.change(severity, { target: { value: 'major' } });
    fireEvent.click(screen.getByRole('switch', { name: 'Require Bug regression coverage' }));
    await waitFor(() => expect(apiMock.updateBoard.mock.calls).toEqual([
      ['board-1', { settings: { bug_test_gate_min_severity: 'major' } }],
      ['board-1', { settings: { require_test_task_for_bug: false } }],
    ]));
  });

  it('synchronizes Board dialog state for the menu, keyboard and banner entry point', () => {
    const changes = vi.fn();
    function ControlledHeader() {
      const [open, setOpen] = useState(false);
      return <Header boardSettingsOpen={open} onBoardSettingsOpenChange={(next) => {
        changes(next);
        setOpen(next);
      }} />;
    }
    render(<ControlledHeader />);
    openHeaderMenu();
    fireEvent.click(screen.getByRole('button', { name: 'Board' }));
    const close = screen.getByRole('button', { name: 'Close board settings' });
    expect(changes.mock.calls).toEqual([[true]]);
    fireEvent.keyDown(close, { key: 'Escape' });
    expect(screen.queryByTestId('board-settings-modal')).not.toBeInTheDocument();

    act(() => window.dispatchEvent(new CustomEvent('okto:open-board-settings')));
    expect(screen.getByRole('tab', { name: 'Board Config' })).toHaveAttribute('aria-selected', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Close board settings' }));
    expect(changes.mock.calls).toEqual([[true], [false], [true], [false]]);
  });

  it.each(['About', 'Knowledge Graph'])(
    'shows Grafx attribution in %s independently of graph loading',
    (entry) => {
      render(<Header />);
      openHeaderMenu();
      fireEvent.click(screen.getByRole('button', { name: entry }));
      expect(screen.getByText('Powered by Okto Grafx')).toBeInTheDocument();
      if (entry === 'About') {
        expect(screen.getByRole('heading', { name: 'Okto Pulse' })).toBeInTheDocument();
        expect(screen.getByText('Pulse Lite · Local edition · v' + __APP_VERSION__)).toBeInTheDocument();
        expect(screen.getByText('License — Elastic License 2.0')).toBeInTheDocument();
      }
    },
  );

  it('announces the menu state and returns keyboard focus after dismissal', () => {
    render(<><Header /><button type="button">After the Header</button></>);
    const menu = screen.getByRole('button', { name: 'Board and application menu' });
    menu.focus();
    expect(menu).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(menu);
    expect(menu).toHaveAttribute('aria-expanded', 'true');
    const board = screen.getByRole('button', { name: 'Board' });
    expect(document.getElementById(menu.getAttribute('aria-controls')!)).toContainElement(board);
    board.focus();
    fireEvent.keyDown(board, { key: 'Escape' });
    expect(board).not.toBeInTheDocument();
    expect(menu).toHaveAttribute('aria-expanded', 'false');
    expect(menu).toHaveFocus();
    fireEvent.click(menu);
    const outside = screen.getByRole('button', { name: 'After the Header' });
    act(() => outside.focus());
    expect(menu).toHaveAttribute('aria-expanded', 'false');
    expect(outside).toHaveFocus();
  });

  it.each([
    ['Board', 'Board', 'Close board settings'],
    ['About', 'About Okto Pulse', 'Close About'],
    ['Knowledge Graph', 'Knowledge Graph', 'Close Knowledge Graph'],
  ])('keeps keyboard focus inside %s and returns it to the Header menu', async (entry, name, closeLabel) => {
    render(<Header />);
    const menu = screen.getByRole('button', { name: 'Board and application menu' });
    fireEvent.click(menu);
    const action = screen.getByRole('button', { name: entry });
    action.focus();
    fireEvent.click(action);
    const dialog = screen.getByRole('dialog', { name });
    const close = within(dialog).getByRole('button', { name: closeLabel });
    await waitFor(() => expect(close).toHaveFocus());
    fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    fireEvent.keyDown(document.activeElement!, { key: 'Tab' });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: 'Escape' });
    expect(dialog).not.toBeInTheDocument();
    expect(menu).toHaveFocus();
  });

  it('returns focus from Help to the Header menu that opened it', () => {
    render(<Header />);
    const menu = screen.getByRole('button', { name: 'Board and application menu' });
    fireEvent.click(menu);
    const helpAction = screen.getByRole('button', { name: 'Help' });
    helpAction.focus();
    fireEvent.click(helpAction);
    const help = screen.getByRole('dialog', { name: 'Help Guide' });
    expect(help).toHaveFocus();
    fireEvent.keyDown(help, { key: 'Escape' });
    expect(help).not.toBeInTheDocument();
    expect(menu).toHaveFocus();
  });

  it('keeps focus inside Agents and returns it to the Header menu after Escape', async () => {
    grant('agent.entity.read', 'agent.entity.create', 'agent.board_access.read');
    apiMock.listMyAgents.mockResolvedValue([]);
    apiMock.listAgentsForBoard.mockResolvedValue([]);

    function HeaderAndAgents() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <Header onOpenAgents={() => setOpen(true)} />
          <AgentsModal isOpen={open} onClose={() => setOpen(false)} />
        </>
      );
    }

    render(<HeaderAndAgents />);
    const menu = screen.getByRole('button', { name: 'Board and application menu' });
    fireEvent.click(menu);
    const agents = screen.getByRole('button', { name: 'Agents' });
    agents.focus();
    fireEvent.click(agents);

    const dialog = screen.getByRole('dialog', { name: 'Agents' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    const close = within(dialog).getByRole('button', { name: 'Close Agents' });
    const newAgent = within(dialog).getByRole('button', { name: 'New Agent' });
    await waitFor(() => expect(close).toHaveFocus());
    fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
    expect(newAgent).toHaveFocus();
    fireEvent.keyDown(newAgent, { key: 'Tab' });
    expect(close).toHaveFocus();

    fireEvent.click(within(dialog).getByRole('button', { name: 'Board Access' }));
    await within(dialog).findByText('No agents with access to this board');
    fireEvent.keyDown(close, { key: 'Escape' });
    expect(dialog).not.toBeInTheDocument();
    expect(menu).toHaveFocus();
  });

  it.each([
    ['revision reader', ['guidelines.revisions.read']],
    ['revision creator', ['guidelines.revisions.create']],
    ['waiver reader', ['guidelines.waiver.read']],
  ])(
    'shows the Guidelines entry for an authorized %s',
    (_label, permissions) => {
      grant(...permissions);
      render(<Header />);

      openHeaderMenu();

      expect(screen.getByTestId('menu-guidelines')).toBeInTheDocument();
    },
  );

  it.each([
    {
      label: 'loading',
      isLoading: true,
      error: null,
      ownerReviewRequired: false,
      permissions: ['guidelines.revisions.read'],
    },
    {
      label: 'permission error',
      isLoading: false,
      error: new Error('permission service unavailable'),
      ownerReviewRequired: false,
      permissions: ['guidelines.revisions.read'],
    },
    {
      label: 'owner review',
      isLoading: false,
      error: null,
      ownerReviewRequired: true,
      permissions: ['guidelines.revisions.read'],
    },
    {
      label: 'explicit deny',
      isLoading: false,
      error: null,
      ownerReviewRequired: false,
      permissions: [],
    },
  ])(
    'hides the Guidelines entry while authority is $label',
    ({
      isLoading,
      error,
      ownerReviewRequired,
      permissions,
    }) => {
      permissionState.isLoading = isLoading;
      permissionState.error = error;
      permissionState.ownerReviewRequired = ownerReviewRequired;
      grant(...permissions);
      render(<Header />);

      openHeaderMenu();

      expect(screen.queryByTestId('menu-guidelines')).not.toBeInTheDocument();
    },
  );

  it('does not read board guidelines when revision-read authority is denied', async () => {
    grant('guidelines.adoption.manage');

    renderOpenHeader();

    const warning = await screen.findByTestId('board-context-warning');
    expect(warning).toHaveTextContent('Board description is empty');
    expect(warning).not.toHaveTextContent('Board guidelines are empty');
    expect(apiMock.getBoardGuidelines).not.toHaveBeenCalled();
  });

  it('enabling automation with no selected types sends all resource types', async () => {
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('toggle-spec-resource-automation'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          auto_derive_spec_resources_enabled: true,
          auto_derive_spec_resource_types: ['knowledge_base', 'architecture', 'mockup'],
        }),
      }),
    );
    const payload = apiMock.updateBoard.mock.calls[0][1].settings;
    expect(Object.prototype.hasOwnProperty.call(payload, 'skip_task_requirement_link_gate_global')).toBe(false);
  });

  it('loads saved closeout and graph query policies and patches only the changed control', async () => {
    boardState.currentBoard = boardWith({
      missing_link_gate: 'blocking',
      bug_learning_closeout: 'blocking',
      kg_query_timeout_ms: 24000,
    });
    renderOpenHeader();
    const missingReferences = screen.getByRole('combobox', { name: 'Missing reference closeout' });
    const bugLearning = screen.getByRole('combobox', { name: 'Bug Learning closeout' });
    const queryTimeout = screen.getByRole('spinbutton', { name: 'Graph query timeout (ms)' });

    expect(missingReferences).toHaveValue('blocking');
    expect(bugLearning).toHaveValue('blocking');
    expect(queryTimeout).toHaveValue(24000);

    fireEvent.change(missingReferences, { target: { value: 'advisory' } });
    fireEvent.change(bugLearning, { target: { value: 'advisory' } });
    fireEvent.change(queryTimeout, { target: { value: '25000' } });
    fireEvent.blur(queryTimeout);

    await waitFor(() => expect(apiMock.updateBoard.mock.calls).toEqual([
      ['board-1', { settings: { missing_link_gate: 'advisory' } }],
      ['board-1', { settings: { bug_learning_closeout: 'advisory' } }],
      ['board-1', { settings: { kg_query_timeout_ms: 25000 } }],
    ]));
  });

  it('opens board settings in the standard modal shell', () => {
    renderOpenHeader();

    const modal = screen.getByTestId('board-settings-modal');

    expect(modal).toHaveClass('modal-content');
    expect(screen.getByRole('dialog', { name: 'Board' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close board settings' })).toBeInTheDocument();
  });

  it('separates board config and global defaults into dedicated tabs', async () => {
    renderOpenHeader();

    // Board Config tab: the shared settings form plus the board-only context warnings.
    expect(screen.getByTestId('board-settings-tab-board-config')).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Agent Governance')).toBeInTheDocument();
    expect(await screen.findByTestId('board-context-warning')).toBeInTheDocument();
    expect(screen.queryByTestId('settings-default-board-config')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('board-settings-tab-global-default'));

    // Global Default tab: the template admin panel. It renders the SAME settings
    // form (parity with Board Config, so 'Agent Governance' appears here too), but
    // without the board-only context warnings — a template has no board to warn about.
    expect(screen.getByTestId('board-settings-tab-global-default')).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByTestId('settings-default-board-config')).toBeInTheDocument();
    expect(await screen.findByTestId('default-board-config-panel')).toBeInTheDocument();
    expect(screen.queryByTestId('board-context-warning')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('board-settings-tab-board-config'));

    expect(screen.getByTestId('board-settings-tab-board-config')).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Agent Governance')).toBeInTheDocument();
    expect(screen.queryByTestId('settings-default-board-config')).not.toBeInTheDocument();
  });

  it('navigates Board settings tabs with arrows before loading the selected panel', async () => {
    renderOpenHeader();
    const boardTab = screen.getByRole('tab', { name: 'Board Config' });
    const defaultsTab = screen.getByRole('tab', { name: 'Global Default' });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Close board settings' })).toHaveFocus());
    act(() => boardTab.focus());
    fireEvent.keyDown(boardTab, { key: 'ArrowRight' });

    expect(defaultsTab).toHaveFocus();
    expect(defaultsTab).toHaveAttribute('tabindex', '0');
    expect(boardTab).toHaveAttribute('tabindex', '-1');
    expect(boardTab).toHaveAttribute('aria-selected', 'true');
    expect(apiMock.getActiveDefaultBoardConfig).not.toHaveBeenCalled();
    const boardPanel = screen.getByRole('tabpanel', { name: 'Board Config' });
    expect(boardPanel.id).toBe(boardTab.getAttribute('aria-controls'));

    fireEvent.keyDown(defaultsTab, { key: 'Enter' });
    expect(defaultsTab).toHaveAttribute('aria-selected', 'true');
    const defaultsPanel = screen.getByRole('tabpanel', { name: 'Global Default' });
    expect(defaultsPanel.id).toBe(defaultsTab.getAttribute('aria-controls'));
    expect(await within(defaultsPanel).findByTestId('default-board-config-panel')).toBeVisible();

    fireEvent.keyDown(defaultsTab, { key: 'Home' });
    expect(boardTab).toHaveFocus();
    fireEvent.keyDown(boardTab, { key: ' ' });
    expect(screen.getByRole('tabpanel', { name: 'Board Config' })).toBeVisible();
    fireEvent.keyDown(boardTab, { key: 'End' });
    expect(defaultsTab).toHaveFocus();
    fireEvent.keyDown(defaultsTab, { key: 'ArrowLeft' });
    expect(boardTab).toHaveFocus();
    expect(apiMock.updateBoard).not.toHaveBeenCalled();
  });

  it('opens the requested Help section through the typed contextual event', () => {
    boardState.currentBoard = boardWith({});
    render(<Header />);

    act(() => {
      openContextualHelp('requirement-lint');
    });

    expect(
      screen.getByRole('heading', {
        name: /Requirement lint — Edition-based advisory findings/i,
      }),
    ).toBeInTheDocument();
  });

  it('opens contextual checklist help without discarding an unsaved mode', async () => {
    apiMock.getChecklistBinding.mockResolvedValue(checklistBinding);
    apiMock.listChecklistTemplates.mockResolvedValue(checklistTemplates);
    renderOpenHeader();

    await waitFor(() =>
      expect(screen.getByTestId('checklist-mode-advisory')).toHaveAttribute(
        'aria-checked',
        'true',
      ),
    );
    fireEvent.click(screen.getByTestId('checklist-mode-blocking'));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Close board settings' })).toHaveFocus());
    const checklistHelp = screen.getByTestId('checklist-help-link');
    checklistHelp.focus();
    fireEvent.click(checklistHelp);

    expect(screen.getByTestId('board-settings-modal')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', {
        name: 'Curated Spec Checklist — Traceable Spec quality governance',
      }),
    ).toBeInTheDocument();

    const help = screen.getByRole('dialog', { name: 'Help Guide' });
    expect(help).toHaveFocus();
    fireEvent.keyDown(help, { key: 'Escape' });

    expect(screen.getByTestId('board-settings-modal')).toBeInTheDocument();
    expect(checklistHelp).toHaveFocus();
    expect(screen.getByTestId('checklist-mode-blocking')).toHaveAttribute(
      'aria-checked',
      'true',
    );
  });

  it('does not send an invalid payload when removing the last active resource type', async () => {
    boardState.currentBoard = boardWith({
      auto_derive_spec_resources_enabled: true,
      auto_derive_spec_resource_types: ['knowledge_base'],
    });
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('spec-resource-type-knowledge_base'));

    expect(apiMock.updateBoard).not.toHaveBeenCalled();
  });

  it('persists selected resource types while automation is active', async () => {
    boardState.currentBoard = boardWith({
      auto_derive_spec_resources_enabled: true,
      auto_derive_spec_resource_types: ['knowledge_base'],
    });
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('spec-resource-type-architecture'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          auto_derive_spec_resource_types: ['knowledge_base', 'architecture'],
        }),
      }),
    );
  });

  it('persists the board-level cognitive closeout skip without changing other settings', async () => {
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('toggle-skip-cognitive-closeout'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          skip_cognitive_consolidation: true,
        }),
      }),
    );
  });

  it('renders Agent Governance controls inside the board settings modal', async () => {
    renderOpenHeader();

    expect(screen.getByText('Agent Governance')).toBeInTheDocument();
    expect(screen.queryByRole('switch', { name: 'Allow agent self-answering' })).not.toBeInTheDocument();
    expect(screen.getByRole('switch', { name: 'Require full context for critical actions' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByTestId('reviewer-separation-mode-warn')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByTestId('reviewer-separation-mode-enforce')).not.toBeInTheDocument();

    const warning = await screen.findByTestId('board-context-warning');
    expect(warning).toHaveTextContent('Board description is empty');
    expect(warning).toHaveTextContent('Board guidelines are empty');
    expect(apiMock.getBoardGuidelines).toHaveBeenCalledWith('board-1');
  });

  it('persists the independent reviewer policy through the board update flow', async () => {
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('reviewer-separation-mode-off'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          reviewer_separation_mode: 'off',
        }),
      }),
    );
  });

  it('preserves historical self-answering settings when another policy changes', async () => {
    boardState.currentBoard = boardWith({ allow_agent_self_answering: false });
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('toggle-full-context-critical-actions'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          require_full_context_for_critical_actions: false,
        }),
      }),
    );
    expect(apiMock.updateBoard.mock.calls[0][1].settings).not.toHaveProperty('allow_agent_self_answering', true);
    expect(apiMock.updateBoard.mock.calls[0][1].settings).not.toHaveProperty('qa_require_role_separation');
  });

  it('persists full-context critical action enforcement without blocking an empty board warning', async () => {
    renderOpenHeader();
    expect(await screen.findByTestId('board-context-warning')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('toggle-full-context-critical-actions'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          require_full_context_for_critical_actions: false,
        }),
      }),
    );
  });

  it('persists the ideation ambiguity gate toggle through the existing board update flow', async () => {
    renderOpenHeader();

    fireEvent.click(screen.getByTestId('toggle-ideation-ambiguity-gate'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          require_ideation_ambiguity_gate: true,
        }),
      }),
    );
  });

  it('renders the ideation ambiguity threshold as five discrete buttons and persists selection', async () => {
    boardState.currentBoard = boardWith({ require_ideation_ambiguity_gate: true, max_ideation_ambiguity: 3 });
    renderOpenHeader();

    for (const value of [1, 2, 3, 4, 5]) {
      expect(screen.getByTestId(`button-max-ideation-ambiguity-${value}`)).toBeInTheDocument();
    }

    fireEvent.click(screen.getByTestId('button-max-ideation-ambiguity-5'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({ max_ideation_ambiguity: 5 }),
      }),
    );
  });

  it('renders and persists the Design System mockup gate mode', async () => {
    renderOpenHeader();

    expect(screen.getByTestId('toggle-design-system-gate')).toHaveAttribute('aria-checked', 'false');

    fireEvent.click(screen.getByTestId('toggle-design-system-gate'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          design_system_gate_mode: 'blocking',
        }),
      }),
    );
  });

  it.each([null, { mode: 'off' }])('refuses incompatible Code Traceability response %j', (policy) => {
    boardState.currentBoard = boardWith({ code_traceability: policy as unknown as CodeTraceabilitySettings });
    renderOpenHeader();
    expect(screen.getByRole('alert')).toHaveTextContent('Code Traceability settings are incompatible');
    expect(screen.queryByLabelText('Code Traceability enforcement mode')).not.toBeInTheDocument();
    expect(apiMock.updateBoard).not.toHaveBeenCalled();
  });

  it('preserves stored Blocking policy', () => {
    boardState.currentBoard = boardWith({ code_traceability: codeTraceabilitySettings('blocking') });
    renderOpenHeader();
    expect(screen.getByLabelText('Code Traceability enforcement mode')).toHaveValue('blocking');
  });

  it('persists the Board-wide Code Evidence Matrix coverage skip', async () => {
    renderOpenHeader();

    fireEvent.click(screen.getByRole('switch', {
      name: 'Skip Code Evidence Matrix coverage',
    }));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith('board-1', {
      settings: { skip_code_evidence_coverage_global: true },
    });
  });

  it('persists ideation ambiguity threshold 1 without using free-text input', async () => {
    boardState.currentBoard = boardWith({ require_ideation_ambiguity_gate: true, max_ideation_ambiguity: 3 });
    renderOpenHeader();

    expect(screen.queryByTestId('input-max-ideation-ambiguity')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('button-max-ideation-ambiguity-1'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({ max_ideation_ambiguity: 1 }),
      }),
    );
  });

  it('hides the ideation ambiguity threshold selector until the gate is enabled', () => {
    renderOpenHeader();
    expect(screen.queryByTestId('input-max-ideation-ambiguity')).not.toBeInTheDocument();
    expect(screen.queryByTestId('button-max-ideation-ambiguity-1')).not.toBeInTheDocument();
    expect(screen.getByTestId('toggle-ideation-ambiguity-gate')).toBeInTheDocument();
  });

  it('persists the refinement ambiguity policy and its bounded 1..5 threshold', async () => {
    boardState.currentBoard = boardWith({
      require_refinement_ambiguity_gate: true,
      max_refinement_ambiguity: 3,
    });
    renderOpenHeader();

    for (const value of [1, 2, 3, 4, 5]) {
      expect(screen.getByTestId(`button-max-refinement-ambiguity-${value}`)).toBeInTheDocument();
    }
    expect(screen.queryByTestId('button-max-refinement-ambiguity-0')).not.toBeInTheDocument();
    expect(screen.queryByTestId('button-max-refinement-ambiguity-6')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('button-max-refinement-ambiguity-5'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({ max_refinement_ambiguity: 5 }),
      }),
    );
  });

  it('keeps the refinement threshold hidden until its policy is enabled', async () => {
    renderOpenHeader();

    expect(screen.getByTestId('toggle-refinement-ambiguity-gate')).toHaveAttribute(
      'aria-checked',
      'false',
    );
    expect(screen.queryByTestId('button-max-refinement-ambiguity-3')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('toggle-refinement-ambiguity-gate'));

    await waitFor(() => expect(apiMock.updateBoard).toHaveBeenCalledTimes(1));
    expect(apiMock.updateBoard).toHaveBeenCalledWith(
      'board-1',
      expect.objectContaining({
        settings: expect.objectContaining({
          require_refinement_ambiguity_gate: true,
        }),
      }),
    );
  });

  it.each(['graphdb', 'eventqueue', 'decaytick'])(
    'ignores retired runtime handoff for %s even with the old permission',
    (initialTab) => {
      const listener = vi.spyOn(window, 'addEventListener');
      render(<Header />);
      act(() => {
        window.dispatchEvent(new CustomEvent('okto:open-runtime-settings', {
          detail: { initialTab },
        }));
      });
      expect(listener.mock.calls.some(([name]) => name === 'okto:open-runtime-settings')).toBe(false);
      expect(screen.queryByTestId('runtime-settings-panel')).not.toBeInTheDocument();
      expect(screen.queryByTestId('menu-settings')).not.toBeInTheDocument();
      listener.mockRestore();
    },
  );

  it('keeps Board and Metrics in the menu without runtime tuning', () => {
    render(<Header />);
    openHeaderMenu();
    expect(screen.queryByTestId('menu-settings')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Board' })).toBeInTheDocument();
    expect(screen.getByTestId('menu-metrics')).toBeInTheDocument();
    expect(screen.queryByText('Event Queue')).not.toBeInTheDocument();
    expect(screen.queryByText('Decay Tick')).not.toBeInTheDocument();
  });

  it('does not update board settings without board.admin.edit', () => {
    grant('guidelines.revisions.read');
    renderOpenHeader();

    const toggle = screen.getByTestId('toggle-spec-resource-automation');
    expect(toggle).toBeDisabled();
    fireEvent.click(toggle);
    expect(apiMock.updateBoard).not.toHaveBeenCalled();
  });

  it('disables board admin and agent menu actions when their exact leaves are denied', () => {
    grant();
    const onCreateBoard = vi.fn();
    const onDeleteBoard = vi.fn();
    const onOpenAgents = vi.fn();
    render(
      <Header
        onCreateBoard={onCreateBoard}
        onDeleteBoard={onDeleteBoard}
        onOpenAgents={onOpenAgents}
      />,
    );

    openHeaderMenu();
    const create = screen.getByRole('button', { name: 'New Dashboard' });
    const agents = screen.getByRole('button', { name: 'Agents' });
    expect(screen.queryByRole('button', { name: 'Presets' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Board' })).toBeEnabled();
    expect(create).toBeDisabled();
    expect(agents).toBeDisabled();
    fireEvent.click(create);
    fireEvent.click(agents);

    act(() => {
      window.dispatchEvent(new CustomEvent('okto:open-board-settings'));
    });
    const remove = screen.getByRole('button', { name: 'Delete board' });
    expect(remove).toBeDisabled();
    fireEvent.click(remove);

    expect(onCreateBoard).not.toHaveBeenCalled();
    expect(onOpenAgents).not.toHaveBeenCalled();
    expect(onDeleteBoard).not.toHaveBeenCalled();
  });
});
