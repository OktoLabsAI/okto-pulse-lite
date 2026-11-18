import { useEffect, useRef, useState } from 'react';
import { DndContext, DragOverlay, KeyboardSensor, PointerSensor, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { Check, Filter, Search, X } from 'lucide-react';
import { SearchInput } from '@/components/shared/SearchInput';
import { PulseLoader } from '@/components/shared/PulseLoader';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { change, details, labelState, list, projectRef, useQuery, type Entity } from '@/services/workspace';
import { showErrorToast } from '@/lib/toastError';
import type { StageProps } from '@/components/board/BoardStageContent';
import { KanbanColumn } from './KanbanColumn';
import { CardModal } from './CardModal';
import { CreateCardModal } from './CreateCardModal';
import { columns, dropAction } from './kanbanDnd';

const FILTER_PILL = 'text-xs px-2 py-1 rounded-full bg-gray-100 text-gray-600 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-400 dark:hover:bg-gray-600 transition-colors';

export function KanbanBoard({ boardId, refreshKey }: StageProps) {
  const [generation, setGeneration] = useState(0);
  const [cardSearch, setCardSearch] = useState('');
  const [specSearch, setSpecSearch] = useState('');
  const [showSpecSearch, setShowSpecSearch] = useState(false);
  const [specFilter, setSpecFilter] = useState<string[]>([]);
  const [draggedId, setDraggedId] = useState('');
  const specDropdown = useRef<HTMLDivElement>(null);
  const [archived, setArchived] = useState(false);
  const [selected, setSelected] = useState<Entity>();
  const [creating, setCreating] = useState(false);
  const [pending, setPending] = useState<{ card: Entity; action: string }>();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const query = useQuery(signal => Promise.all([
    details(projectRef(boardId), 'cards', signal), list(projectRef(boardId), 'specs', signal),
  ]), [boardId, refreshKey, generation]);
  const [cards, specs] = query.data ?? [[], []];
  const dragged = cards.find(card => card.id === draggedId);
  const names = new Map(specs.map(spec => [spec.id, spec.title]));
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }), useSensor(KeyboardSensor));
  const filtered = cards.filter(card => (archived || !card.archived)
    && (!specFilter.length || specFilter.includes(card.spec_id ?? ''))
    && `${card.title} ${card.objective ?? ''}`.toLowerCase().includes(cardSearch.trim().toLowerCase()));
  const refresh = () => setGeneration(value => value + 1);

  useEffect(() => {
    if (!showSpecSearch) return;
    const dismiss = (event: PointerEvent) => {
      if (!specDropdown.current?.contains(event.target as Node)) setShowSpecSearch(false);
    };
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [showSpecSearch]);

  function toggleSpec(id: string) {
    setSpecFilter(ids => ids.includes(id) ? ids.filter(current => current !== id) : [...ids, id]);
  }

  async function move(card: Entity, action: string, explanation?: string) {
    setBusy(true);
    try {
      await change(card, action, explanation);
      setPending(undefined);
      setReason('');
      refresh();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  function handleDrop({ active, over }: DragEndEvent) {
    setDraggedId('');
    const card = cards.find(row => row.id === active.id);
    if (!card || !over || busy) return;
    const action = dropAction(card.state, String(over.id));
    if (!action) return;
    if (action === 'block' || action === 'cancel') setPending({ card, action });
    else void move(card, action);
  }

  return <div className="flex h-full min-h-0 flex-col">
    <div className="mb-3 flex shrink-0 flex-wrap items-center gap-1.5">
      <SearchInput value={cardSearch} onChange={setCardSearch} placeholder="Search cards…" testId="cards-search" className="mr-2" />
      {cardSearch && <span className="text-[10px] text-gray-400">{filtered.length} of {cards.length} cards</span>}
      <Filter size={14} className="text-gray-400 shrink-0" />
      {specs.filter(spec => specFilter.includes(spec.id)).map(spec =>
        <button key={spec.id} onClick={() => toggleSpec(spec.id)} className="text-xs px-2 py-1 rounded-full bg-violet-600 text-white flex items-center gap-1" title={spec.title}>
          {spec.title.length > 25 ? spec.title.slice(0, 22) + '...' : spec.title}<X size={10} />
        </button>
      )}
      <div className="relative" ref={specDropdown}>
        <button className={FILTER_PILL + ' flex items-center gap-1'} aria-expanded={showSpecSearch}
          onClick={() => { setShowSpecSearch(value => !value); setSpecSearch(''); }}><Search size={10} />Filter specs...</button>
        {showSpecSearch && <div className="absolute left-0 top-full mt-1 w-72 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg shadow-xl z-50 overflow-hidden"
          onKeyDown={event => { if (event.key === 'Escape') setShowSpecSearch(false); }}>
          <div className="p-2 border-b border-gray-200 dark:border-gray-700">
            <input type="search" value={specSearch} onChange={event => setSpecSearch(event.target.value)} placeholder="Search specs..." autoFocus
              className="w-full px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-900 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-violet-500" />
          </div>
          <div className="max-h-48 overflow-y-auto">
            {specs.filter(spec => spec.title.toLowerCase().includes(specSearch.trim().toLowerCase())).map(spec =>
              <button key={spec.id} onClick={() => toggleSpec(spec.id)} className="w-full text-left px-3 py-2 text-xs flex items-center gap-2 hover:bg-gray-50 dark:hover:bg-gray-700/50">
                <span className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${specFilter.includes(spec.id) ? 'bg-violet-600 border-violet-600 text-white' : 'border-gray-300 dark:border-gray-600'}`}>
                  {specFilter.includes(spec.id) && <Check size={10} />}
                </span>
                <span className="truncate">{spec.title}</span><span className="ml-auto text-[10px] text-gray-400">{labelState(spec.state)}</span>
              </button>
            )}
            {!specs.some(spec => spec.title.toLowerCase().includes(specSearch.trim().toLowerCase())) && <p className="px-3 py-4 text-xs text-gray-400 text-center">No matching specs</p>}
          </div>
          {!!specFilter.length && <button className="p-2 text-xs text-blue-600 dark:text-blue-400 hover:underline"
            onClick={() => { setSpecFilter([]); setShowSpecSearch(false); }}>Clear all filters</button>}
        </div>}
      </div>
      <button onClick={() => setArchived(value => !value)} className={`ml-auto ${archived ? 'text-xs px-2 py-1 rounded-full bg-amber-500 text-white' : FILTER_PILL}`}>
        {archived ? 'Hide archived' : 'Show archived'}
      </button>
    </div>
    {query.error ? <p role="alert" className="mb-3 text-sm text-red-600">{query.error}</p>
      : query.loading && !query.data ? <PulseLoader size="sm" label="Loading cards..." />
      : <div className="min-h-0 flex-1 overflow-hidden" aria-busy={query.loading}>
      <DndContext sensors={sensors} onDragEnd={handleDrop} onDragStart={event => setDraggedId(String(event.active.id))} onDragCancel={() => setDraggedId('')}>
        <div className="flex h-full gap-4 overflow-x-auto overflow-y-hidden pb-4">
          {columns.map(({ state, color }) => <KanbanColumn key={state} state={state} color={color}
            cards={filtered.filter(card => card.state === state)} specNames={names} onOpen={setSelected}
            onCreate={state === 'not_started' ? () => setCreating(true) : undefined} />)}
        </div>
        <DragOverlay>{dragged && <div className="kanban-card shadow-lg rotate-2"><h4 className="font-medium text-sm">{dragged.title}</h4></div>}</DragOverlay>
      </DndContext>
      </div>}
    {creating && <CreateCardModal boardId={boardId} specs={specs}
      onClose={() => setCreating(false)} onSaved={() => { setCreating(false); refresh(); }} />}
    {selected && <CardModal card={selected} specs={specs} onClose={() => setSelected(undefined)} onSaved={refresh} />}
    {pending && <EntityModal title={`${labelState(pending.action)} card`} onClose={() => { setPending(undefined); setReason(''); }}>
      <form onSubmit={event => { event.preventDefault(); if (reason.trim() && !busy) void move(pending.card, pending.action, reason.trim()); }}>
        <div className="modal-body"><Field name="Reason *"><input className={fieldClass} autoFocus required value={reason} onChange={event => setReason(event.target.value)} /></Field></div>
        <div className="modal-footer"><button className="btn btn-primary" type="submit" disabled={busy || !reason.trim()}>Confirm {pending.action}</button></div>
      </form>
    </EntityModal>}
  </div>;
}
