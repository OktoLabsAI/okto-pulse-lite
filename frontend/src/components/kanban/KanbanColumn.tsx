import { useState } from 'react';
import { useDroppable } from '@dnd-kit/core';
import { Bug, ListChecks, Plus } from 'lucide-react';
import { labelState, type Entity } from '@/services/workspace';
import { KanbanCard } from './KanbanCard';

export function KanbanColumn({ state, color, cards, specNames, onCreate, onOpen }: {
  state: string; color: string; cards: Entity[]; specNames: Map<string, string>;
  onCreate?: () => void; onOpen: (card: Entity) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: state });
  const [activeTypes, setActiveTypes] = useState(['task', 'bug']);
  const bugs = cards.filter(card => card.kind === 'bug').length;
  const kinds = [{ key: 'task', label: 'Task', count: cards.length - bugs, Icon: ListChecks,
    active: 'bg-slate-100 text-slate-600 dark:bg-slate-800/80 dark:text-slate-300' },
    { key: 'bug', label: 'Bug', count: bugs, Icon: Bug,
      active: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' }];
  const filtered = cards.filter(card => activeTypes.includes(card.kind ?? 'task'));
  return <section ref={setNodeRef} aria-label={labelState(state)}
    className={`kanban-column h-full min-h-0 border-t-4 ${color} transition-all duration-200 ${isOver ? 'ring-2 ring-blue-400 ring-inset bg-blue-50/50 dark:bg-blue-900/20' : ''}`}>
    <div className="mb-3 shrink-0">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <h3 className="truncate font-display text-xs font-semibold uppercase tracking-wider text-gray-700 dark:text-gray-200">{labelState(state)}</h3>
            <span className="inline-flex shrink-0 items-center rounded bg-gray-200 px-1.5 py-0.5 text-xs font-semibold text-gray-600 dark:bg-gray-600 dark:text-gray-200">{cards.length}</span>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-1.5 text-[10px] font-semibold">
            {kinds.map(({ key, label, Icon, count, active }) => <button key={key} type="button" aria-pressed={activeTypes.includes(key)}
              aria-label={`${count} ${key} cards`} title={`${activeTypes.includes(key) ? 'Hide' : 'Show'} ${label} cards (${count})`}
              onClick={() => setActiveTypes(types => types.includes(key) ? types.filter(type => type !== key) : [...types, key])}
              className={`inline-flex min-w-0 items-center justify-between gap-1 rounded-md px-1.5 py-1 transition-colors ${activeTypes.includes(key)
                ? active : 'bg-gray-100 text-gray-400 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-500 dark:hover:bg-gray-700'}`}>
              <span className="inline-flex min-w-0 items-center gap-1"><Icon size={11} className="shrink-0" /><span className="truncate">{label}</span></span>
              <span>{count}</span>
            </button>)}
          </div>
        </div>
        {onCreate && <button onClick={onCreate} title="Add card" aria-label={`Add card to ${labelState(state)}`}
          className="shrink-0 rounded p-1 text-gray-400 hover:bg-gray-200 hover:text-gray-600 dark:hover:bg-gray-700 dark:hover:text-gray-300"><Plus size={16} /></button>}
      </div>
    </div>
    <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
      {filtered.map(card => <KanbanCard key={card.id} card={card} spec={specNames.get(card.spec_id ?? '')} onClick={() => onOpen(card)} />)}
      {!filtered.length && <div className={`flex items-center justify-center rounded-lg border-2 border-dashed py-10 text-sm transition-colors ${
        isOver ? 'border-blue-400 bg-blue-50 text-blue-500 dark:bg-blue-900/30 dark:border-blue-500 dark:text-blue-400'
          : 'border-gray-300 text-gray-400 dark:border-gray-600 dark:text-gray-500'}`}>
        {isOver ? 'Drop here' : 'No cards'}
      </div>}
      {!!filtered.length && isOver && <div className="flex items-center justify-center rounded-lg border-2 border-dashed border-blue-400 bg-blue-50 dark:bg-blue-900/30 dark:border-blue-500 py-3 text-sm text-blue-500 dark:text-blue-400">Drop here</div>}
    </div>
  </section>;
}
