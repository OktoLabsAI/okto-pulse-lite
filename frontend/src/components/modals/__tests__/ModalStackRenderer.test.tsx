import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ModalStackProvider, useModalStack, type ModalStackEntry } from '@/contexts/ModalStackContext';
import type { SpecSummary } from '@/types';
import { RefinementEvidenceMatrixNavigation } from '@/components/refinements/RefinementModal';
import type { KGNode } from '@/types/knowledge-graph';
import * as kgApi from '@/services/kg-api';
import { ModalStackRenderer } from '../ModalStackRenderer';

const specModalSpy = vi.hoisted(() => vi.fn());
const cardStore = vi.hoisted(() => ({ openCardModal: vi.fn(), closeCardModal: vi.fn() }));

function OldLinkProbe() {
  const { push, stack } = useModalStack();
  return <>
    <button onClick={() => push({ type: 'spec', id: 'current' })}>Current Spec</button>
    <button onClick={() => push({ type: 'sprint', id: 'retired' } as unknown as ModalStackEntry)}>Old link</button>
    <output data-testid="stack-depth">{stack.length}</output>
  </>;
}

it('ignores a retired Sprint link without losing the current Spec or adding a modal', () => {
  render(<ModalStackProvider><OldLinkProbe /><ModalStackRenderer boardId="board-1" /></ModalStackProvider>);
  fireEvent.click(screen.getByText('Old link'));
  expect(screen.getByTestId('stack-depth')).toHaveTextContent('0');
  fireEvent.click(screen.getByText('Current Spec'));
  fireEvent.click(screen.getByText('Old link'));
  expect(screen.getByTestId('stack-depth')).toHaveTextContent('1');
  expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'current' }));
});

vi.mock('@/components/specs/SpecModal', () => ({
  SpecModal: (props: Record<string, unknown>) => {
    specModalSpy(props);
    return <div data-testid="stacked-spec-modal" />;
  },
}));
vi.mock('@/components/kanban/CardModal', () => ({ CardModal: () => null }));
vi.mock('@/components/stories', () => ({ StoryModal: () => null }));
vi.mock('@/components/ideations/IdeationModal', () => ({ IdeationModal: () => null }));
vi.mock('@/components/refinements/RefinementModal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/components/refinements/RefinementModal')>();
  return { ...actual, RefinementModal: () => null };
});
vi.mock('@/services/kg-api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/kg-api')>()),
  getNodeDetail: vi.fn(),
}));
vi.mock('@/components/knowledge/NodeDetailPanel', () => ({
  NodeDetailPanel: ({ node, boardId, onClose }: { node: KGNode; boardId: string; onClose: () => void }) => {
    const { push } = useModalStack();
    return <>
      <h3>{node.title}</h3>
      <button onClick={onClose}>Close panel</button>
      <button onClick={() => push({ type: 'kg_node', id: 'related', boardId })}>Related node</button>
    </>;
  },
}));
vi.mock('@/services/api', () => ({
  useDashboardApi: () => ({ listTopics: vi.fn().mockResolvedValue([]) }),
}));
vi.mock('@/store/dashboard', () => ({
  useDashboardStore: (selector: (state: Record<string, unknown>) => unknown) => selector(cardStore),
}));

function spec(id: string, title: string): SpecSummary {
  return {
    id,
    board_id: 'board-1',
    ideation_id: null,
    refinement_id: 'refinement-1',
    title,
    description: null,
    status: 'draft',
    edition: 1,
    version: 1,
    assignee_id: null,
    created_by: 'user-1',
    created_at: '2026-08-22T12:00:00Z',
    updated_at: '2026-08-22T12:00:00Z',
    labels: [],
  };
}

function activateFocusedButtonWithEnter(button: HTMLButtonElement) {
  button.focus();
  expect(button).toHaveFocus();
  fireEvent.keyDown(button, { key: 'Enter', code: 'Enter' });
  // jsdom does not execute the native Enter default action, so dispatch the
  // corresponding click through Testing Library's React-aware event wrapper.
  fireEvent.click(button);
  fireEvent.keyUp(button, { key: 'Enter', code: 'Enter' });
}

describe('ModalStackRenderer Spec tab routing', () => {
  it('opens the exact referenced card and resynchronizes Back without caller store writes', () => {
    function Navigation() {
      const { push } = useModalStack();
      return <>
        <button onClick={() => push({ type: 'spec', id: 'source' })}>Spec</button>
        <button onClick={() => push({ type: 'card', id: 'card-a' })}>First card</button>
        <button onClick={() => push({ type: 'card', id: 'card-b' })}>Second card</button>
      </>;
    }
    cardStore.openCardModal.mockClear();
    cardStore.closeCardModal.mockClear();
    render(<ModalStackProvider><Navigation /><ModalStackRenderer boardId="board-1" /></ModalStackProvider>);
    fireEvent.click(screen.getByText('Spec'));
    fireEvent.click(screen.getByText('First card'));
    expect(cardStore.openCardModal).toHaveBeenLastCalledWith('card-a');
    fireEvent.click(screen.getByText('Second card'));
    expect(cardStore.openCardModal).toHaveBeenLastCalledWith('card-b');
    fireEvent.click(screen.getByTestId('modal-stack-back'));
    expect(cardStore.openCardModal).toHaveBeenLastCalledWith('card-a');
    fireEvent.click(screen.getByTestId('modal-stack-back'));
    expect(cardStore.closeCardModal).toHaveBeenCalled();
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'source' }));
  });
  it('keeps a Discovery board across nested modals and Back without changing the active board', () => {
    function Navigation() {
      const { push } = useModalStack();
      return <>
        <button onClick={() => push({ type: 'spec', id: 'source', boardId: 'discovery-board' })}>Source</button>
        <button onClick={() => push({ type: 'spec', id: 'child' })}>Child</button>
        <button onClick={() => push({ type: 'spec', id: 'source', boardId: 'active-board' })}>Other board</button>
      </>;
    }
    render(<ModalStackProvider><Navigation /><ModalStackRenderer boardId="active-board" /></ModalStackProvider>);
    fireEvent.click(screen.getByText('Source'));
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'source', boardId: 'discovery-board' }));
    fireEvent.click(screen.getByText('Child'));
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'child', boardId: 'discovery-board' }));
    fireEvent.click(screen.getByTestId('modal-stack-back'));
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'source', boardId: 'discovery-board' }));
    fireEvent.click(screen.getByText('Other board'));
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'source', boardId: 'active-board' }));
    fireEvent.click(screen.getByTestId('modal-stack-back'));
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({ specId: 'source', boardId: 'discovery-board' }));
  });

  it('ts_e352303b — routes the real single-Spec keyboard action to its Evidence Matrix tab', () => {
    specModalSpy.mockClear();
    render(
      <ModalStackProvider>
        <RefinementEvidenceMatrixNavigation
          specs={[spec('spec-checkout', 'Checkout contract')]}
        />
        <ModalStackRenderer boardId="board-1" />
      </ModalStackProvider>,
    );

    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
    activateFocusedButtonWithEnter(screen.getByRole('button', {
      name: 'Open Code Evidence Matrix for Checkout contract',
    }));

    expect(screen.getByTestId('stacked-spec-modal')).toBeInTheDocument();
    expect(specModalSpy).toHaveBeenLastCalledWith(expect.objectContaining({
      specId: 'spec-checkout',
      boardId: 'board-1',
      initialTab: 'evidence-matrix',
    }));
  });
});

function OpenGraphNode() {
  const { push } = useModalStack();
  return <button onClick={() => push({ type: 'kg_node', id: 'original' })}>Open graph node</button>;
}

describe('ModalStackRenderer graph-node keyboard navigation', () => {
  function renderGraphStack() {
    vi.mocked(kgApi.getNodeDetail).mockImplementation(async (_boardId, id) => ({
      id, title: id, node_type: 'Decision', source_confidence: 0.8, relevance_score: 0.9,
    }));
    render(<ModalStackProvider><OpenGraphNode /><ModalStackRenderer boardId="board-1" /></ModalStackProvider>);
    const opener = screen.getByRole<HTMLButtonElement>('button', { name: 'Open graph node' });
    activateFocusedButtonWithEnter(opener);
    return opener;
  }

  it('focuses node details on open and returns focus to the opener on Escape', async () => {
    const opener = renderGraphStack();
    const modal = screen.getByRole('dialog', { name: 'Node detail' });
    await within(modal).findByRole('heading', { name: 'original' });
    await waitFor(() => expect(modal).toContainElement(document.activeElement as HTMLElement));
    fireEvent.keyDown(document.activeElement!, { key: 'Escape' });
    expect(modal).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it('includes Back in the drill-down focus order and opens the previous node', async () => {
    renderGraphStack();
    const original = screen.getByRole('dialog', { name: 'Node detail' });
    activateFocusedButtonWithEnter(await within(original).findByRole<HTMLButtonElement>('button', { name: 'Related node' }));
    const related = screen.getByRole('dialog', { name: 'Node detail' });
    await within(related).findByRole('heading', { name: 'related' });
    const back = within(related).getByRole<HTMLButtonElement>('button', { name: /Back/ });
    const last = within(related).getByRole('button', { name: 'Related node' });
    last.focus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(back).toHaveFocus();
    fireEvent.keyDown(back, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
    activateFocusedButtonWithEnter(back);
    const previous = screen.getByRole('dialog', { name: 'Node detail' });
    expect(await within(previous).findByRole('heading', { name: 'original' })).toBeVisible();
    expect(screen.queryByTestId('modal-stack-back')).not.toBeInTheDocument();
  });
});
