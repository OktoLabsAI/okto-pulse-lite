import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AgentsModal } from './AgentsModal';
import type { Agent, AgentSummary } from '@/types';

const apiMock = vi.hoisted(() => ({
  createAgent: vi.fn(),
  deleteAgent: vi.fn(),
  grantAgentBoardAccess: vi.fn(),
  listAgentsForBoard: vi.fn(),
  listMyAgents: vi.fn(),
  listPresets: vi.fn(),
  regenerateAgentKey: vi.fn(),
  revokeAgentBoardAccess: vi.fn(),
}));
const permissionState = vi.hoisted(() => ({
  denied: new Set<string>(),
}));

vi.mock('@/services/api', () => ({
  useDashboardApi: () => apiMock,
}));

vi.mock('@/hooks/usePermissions', () => ({
  usePermissions: () => ({
    preset: 'full_control',
    isLoading: false,
    error: null,
    ownerReviewRequired: false,
    has: (flag: string) => !permissionState.denied.has(flag),
  }),
}));

vi.mock('@/store/dashboard', () => ({
  useCurrentBoard: () => ({
    id: 'board-1',
    name: 'Board One',
    owner_id: 'owner-1',
    agents: [],
    settings: {},
  }),
}));

vi.mock('react-hot-toast', () => ({
  default: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

function agent(id: string, name: string): Agent {
  return {
    id,
    name,
    description: null,
    objective: null,
    is_active: true,
    permission_flags: null,
    preset_id: null,
    created_by: 'owner-1',
    created_at: '2026-07-03T00:00:00Z',
    last_used_at: null,
  };
}

describe('AgentsModal reveal-once credentials', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    permissionState.denied = new Set();
    apiMock.listAgentsForBoard.mockResolvedValue([]);
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.stubEnv('VITE_MCP_PORT', '8101');
    vi.stubGlobal('OKTO_PULSE_CONFIG', undefined);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it('uses the native Agent contract and reveals only newly created keys', async () => {
    apiMock.listMyAgents.mockResolvedValue([agent('agent-1', 'Existing Agent')]);
    apiMock.createAgent.mockResolvedValue({
      agent: agent('agent-2', 'New Agent'),
      reveal_once_secret: 'dash_new_secret',
      message: 'Copy this key now.',
    });

    render(<AgentsModal isOpen onClose={() => {}} />);

    await screen.findByText('Existing Agent');
    fireEvent.click(screen.getByText('Existing Agent'));

    expect(screen.getByText('Hidden. Regenerate to reveal a new key.')).toBeInTheDocument();
    expect(screen.getByTitle('Regenerate key')).toBeEnabled();
    expect(screen.queryByText('dash_new_secret')).not.toBeInTheDocument();
    const hiddenCodex = screen.getByRole('button', { name: 'Codex (CLI)' });
    expect(hiddenCodex).toBeDisabled();
    fireEvent.click(hiddenCodex);
    expect(navigator.clipboard.writeText).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /okto cli/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /new agent/i }));
    fireEvent.change(screen.getByPlaceholderText('Ex: Claude Assistant'), {
      target: { value: 'New Agent' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^create agent$/i }));

    await screen.findByText('dash_new_secret');
    fireEvent.click(screen.getByRole('button', { name: 'Codex (CLI)' }));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      'codex mcp add okto-pulse --url "http://127.0.0.1:8101/mcp?api_key=dash_new_secret"',
    );
    fireEvent.click(screen.getByText('Existing Agent'));
    expect(screen.getByText('Hidden. Regenerate to reveal a new key.')).toBeInTheDocument();
    expect(screen.queryByText('dash_new_secret')).not.toBeInTheDocument();
    expect(apiMock.createAgent.mock.calls[0][0]).not.toHaveProperty('permissions');
    expect(apiMock.createAgent.mock.calls[0][0]).not.toHaveProperty('preset_id');
    expect(apiMock.listPresets).not.toHaveBeenCalled();
    expect(apiMock.createAgent).toHaveBeenCalledWith({
      name: 'New Agent',
      description: undefined,
      objective: undefined,
    });
  });

  it('stores regenerated keys only in local reveal state for copy/config actions', async () => {
    apiMock.listMyAgents.mockResolvedValue([agent('agent-1', 'Claude Agent')]);
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: agent('agent-1', 'Claude Agent'),
      reveal_once_secret: 'dash_rotated_secret',
      message: 'Copy this key now.',
    });

    render(<AgentsModal isOpen onClose={() => {}} />);

    await screen.findByText('Claude Agent');
    fireEvent.click(screen.getByTitle('Regenerate key'));

    await screen.findByText('dash_rotated_secret');
    fireEvent.click(screen.getByTitle('claude_desktop_config.json'));

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('api_key=dash_rotated_secret'),
      );
    });
  });

  it('clears revealed keys on close and does not rehydrate them after reopen', async () => {
    apiMock.listMyAgents.mockResolvedValue([agent('agent-1', 'Claude Agent')]);
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: agent('agent-1', 'Claude Agent'),
      reveal_once_secret: 'dash_rotated_secret',
      message: 'Copy this key now.',
    });

    const { rerender } = render(<AgentsModal isOpen onClose={() => {}} />);

    await screen.findByText('Claude Agent');
    fireEvent.click(screen.getByTitle('Regenerate key'));
    await screen.findByText('dash_rotated_secret');

    rerender(<AgentsModal isOpen={false} onClose={() => {}} />);
    expect(screen.queryByText('dash_rotated_secret')).not.toBeInTheDocument();

    rerender(<AgentsModal isOpen onClose={() => {}} />);
    await screen.findByText('Claude Agent');
    fireEvent.click(screen.getByText('Claude Agent'));

    expect(screen.queryByText('dash_rotated_secret')).not.toBeInTheDocument();
    expect(screen.getByText('Hidden. Regenerate to reveal a new key.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Codex (CLI)' })).toBeDisabled();
  });

  it('replaces the copied Codex credential after key rotation and honors the runtime MCP URL', async () => {
    vi.stubGlobal('OKTO_PULSE_CONFIG', { MCP_URL: 'https://pulse.example.test/graph-service/' });
    apiMock.listMyAgents.mockResolvedValue([]);
    apiMock.createAgent.mockResolvedValue({
      agent: agent('agent-1', 'Codex Agent'),
      reveal_once_secret: 'dash_new_secret',
    });
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: agent('agent-1', 'Codex Agent'),
      reveal_once_secret: 'dash_rotated_secret',
    });

    render(<AgentsModal isOpen onClose={() => {}} />);
    await screen.findByText('No agents registered');
    fireEvent.click(screen.getByRole('button', { name: /new agent/i }));
    fireEvent.change(screen.getByPlaceholderText('Ex: Claude Assistant'), {
      target: { value: 'Codex Agent' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^create agent$/i }));
    await screen.findByText('dash_new_secret');
    fireEvent.click(screen.getByRole('button', { name: 'Codex (CLI)' }));
    expect(navigator.clipboard.writeText).toHaveBeenLastCalledWith(
      'codex mcp add okto-pulse --url "https://pulse.example.test/graph-service/mcp?api_key=dash_new_secret"',
    );

    fireEvent.click(screen.getByTitle('Regenerate key'));
    await screen.findByText('dash_rotated_secret');
    fireEvent.click(screen.getByRole('button', { name: 'Codex (CLI)' }));
    expect(navigator.clipboard.writeText).toHaveBeenLastCalledWith(
      'codex mcp add okto-pulse --url "https://pulse.example.test/graph-service/mcp?api_key=dash_rotated_secret"',
    );
    expect(screen.queryByText('dash_new_secret')).not.toBeInTheDocument();
    expect(screen.getByText(/run the new command and restart your Codex session/)).toBeInTheDocument();
  });

  it('uses the configured fallback port and URL-encodes credentials in the Codex command', async () => {
    vi.stubEnv('VITE_MCP_PORT', '9101');
    apiMock.listMyAgents.mockResolvedValue([agent('agent-1', 'Codex Agent')]);
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: agent('agent-1', 'Codex Agent'),
      reveal_once_secret: 'test-only+&=#"$`/ value',
    });

    render(<AgentsModal isOpen onClose={() => {}} />);
    await screen.findByText('Codex Agent');
    fireEvent.click(screen.getByTitle('Regenerate key'));
    const codexButton = await screen.findByRole('button', { name: 'Codex (CLI)' });
    fireEvent.click(codexButton);
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      'codex mcp add okto-pulse --url "http://127.0.0.1:9101/mcp?api_key=test-only%2B%26%3D%23%22%24%60%2F%20value"',
    );
  });

  it('keeps the reveal-once buffer while switching between agent panels', async () => {
    apiMock.listMyAgents.mockResolvedValue([agent('agent-1', 'Claude Agent')]);
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: agent('agent-1', 'Claude Agent'),
      reveal_once_secret: 'dash_rotated_secret',
    });

    render(<AgentsModal isOpen onClose={() => {}} />);

    await screen.findByText('Claude Agent');
    fireEvent.click(screen.getByTitle('Regenerate key'));
    await screen.findByText('dash_rotated_secret');
    fireEvent.click(screen.getByRole('button', { name: 'Board Access' }));
    await screen.findByText('No agents with access to this board');
    fireEvent.click(screen.getByRole('button', { name: 'My Agents' }));

    expect(screen.getByText('dash_rotated_secret')).toBeInTheDocument();
    fireEvent.click(screen.getByTitle('claude_desktop_config.json'));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      expect.stringContaining('api_key=dash_rotated_secret'),
    );
  });

  it('keeps the reveal-once buffer through refetch while the modal stays open', async () => {
    const original = agent('agent-1', 'Claude Agent');
    const refreshed = { ...original, name: 'Refreshed Agent' };
    apiMock.listMyAgents.mockResolvedValueOnce([original]).mockResolvedValueOnce([refreshed]);
    apiMock.regenerateAgentKey.mockResolvedValue({
      agent: original,
      reveal_once_secret: 'dash_rotated_secret',
    });
    const props = { isOpen: true, onClose: vi.fn() };
    const { rerender } = render(<AgentsModal {...props} />);

    await screen.findByText(original.name);
    fireEvent.click(screen.getByTitle('Regenerate key'));
    await screen.findByText('dash_rotated_secret');

    permissionState.denied.add('agent.entity.read');
    rerender(<AgentsModal {...props} />);
    expect(screen.queryByText('dash_rotated_secret')).not.toBeInTheDocument();
    expect(apiMock.listMyAgents).toHaveBeenCalledTimes(1);

    permissionState.denied.delete('agent.entity.read');
    rerender(<AgentsModal {...props} />);
    await screen.findByText(refreshed.name);
    expect(apiMock.listMyAgents).toHaveBeenCalledTimes(2);
    expect(screen.getByText('dash_rotated_secret')).toBeInTheDocument();
    fireEvent.click(screen.getByTitle('claude_desktop_config.json'));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      expect.stringContaining('api_key=dash_rotated_secret'),
    );
  });

  it('grants or revokes board access without editing a legacy preset or ceiling', async () => {
    const existing = {
      ...agent('agent-board', 'Board Agent'),
      preset_id: 'legacy-preset',
      permission_flags: { board: { read: false } },
    };
    const summary: AgentSummary = {
      ...existing,
      permission_overrides: { board: { read: false } },
    };
    apiMock.listMyAgents.mockResolvedValue([existing]);
    apiMock.listAgentsForBoard
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([summary])
      .mockResolvedValueOnce([]);
    apiMock.grantAgentBoardAccess.mockResolvedValue(undefined);
    apiMock.revokeAgentBoardAccess.mockResolvedValue(undefined);

    render(<AgentsModal isOpen onClose={() => {}} />);
    fireEvent.click(await screen.findByText(existing.name));
    expect(screen.queryByText('Permissions')).not.toBeInTheDocument();
    expect(screen.queryByText('Permission Preset')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Board Access' }));
    await screen.findByText('No agents with access to this board');
    fireEvent.change(screen.getByRole('combobox'), { target: { value: existing.id } });
    fireEvent.click(screen.getByRole('button', { name: 'Grant Access' }));

    const revoke = await screen.findByRole('button', { name: 'Revoke' });
    expect(apiMock.grantAgentBoardAccess).toHaveBeenCalledWith(existing.id, 'board-1');
    expect(screen.queryByText(/permission overrides/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /edit board access/i })).not.toBeInTheDocument();
    expect(apiMock.listPresets).not.toHaveBeenCalled();
    fireEvent.click(revoke);
    await screen.findByText('No agents with access to this board');
    expect(apiMock.revokeAgentBoardAccess).toHaveBeenCalledWith(existing.id, 'board-1');
  });

  it('does not issue agent reads when the exact read leaves are denied', async () => {
    permissionState.denied = new Set([
      'agent.entity.read',
      'agent.board_access.read',
    ]);
    apiMock.listMyAgents.mockResolvedValue([]);

    render(<AgentsModal isOpen onClose={() => {}} />);

    expect(await screen.findByText('You do not have permission to view agents')).toBeInTheDocument();
    expect(apiMock.listMyAgents).not.toHaveBeenCalled();
    expect(apiMock.listPresets).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /board access/i }));
    expect(await screen.findByText('You do not have permission to view board access')).toBeInTheDocument();
    expect(apiMock.listAgentsForBoard).not.toHaveBeenCalled();
  });

  it('requires agent.api_key.rotate before invoking key rotation', async () => {
    permissionState.denied = new Set(['agent.api_key.rotate']);
    apiMock.listMyAgents.mockResolvedValue([agent('agent-locked', 'Locked Agent')]);

    render(<AgentsModal isOpen onClose={() => {}} />);

    await screen.findByText('Locked Agent');
    const rotate = screen.getByTitle('Regenerate key');
    expect(rotate).toBeDisabled();
    fireEvent.click(rotate);
    expect(apiMock.regenerateAgentKey).not.toHaveBeenCalled();
  });
});
