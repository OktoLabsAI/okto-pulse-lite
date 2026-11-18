import { useDraggable } from '@dnd-kit/core';
import { CSS } from '@dnd-kit/utilities';
import { Bug, FileText, GripVertical } from 'lucide-react';
import type { Entity } from '@/services/workspace';

export function KanbanCard({ card, spec, onClick }: { card: Entity; spec?: string; onClick: () => void }) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, isDragging } =
    useDraggable({ id: card.id, disabled: card.archived });
  const bug = card.kind === 'bug';
  return <div ref={setNodeRef} style={{ transform: CSS.Translate.toString(transform), zIndex: isDragging ? 10 : undefined, position: 'relative' }}
    className={`kanban-card ${isDragging ? 'dragging' : ''} ${bug ? 'border-red-300 dark:border-red-500/40' : ''} ${card.archived ? 'opacity-50' : ''}`}>
    <div className="flex items-start gap-2">
      <button type="button" ref={setActivatorNodeRef} title="Move card" aria-label={`Move ${card.title}`} disabled={card.archived}
        className="mt-0.5 py-2 px-1 -ml-1 text-gray-400 rounded self-stretch flex items-center cursor-grab hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-600"
        {...attributes} {...listeners}><GripVertical size={14} /></button>
      <button type="button" className="flex-1 min-w-0 cursor-pointer text-left" onClick={onClick}>
        <div className="flex items-center gap-1.5">
          {bug && <span className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300 uppercase tracking-wide"><Bug size={10} />bug</span>}
          <h4 className="font-medium text-sm text-gray-900 dark:text-gray-100 truncate">{card.title}</h4>
        </div>
        <p className="mt-1 line-clamp-2 text-xs text-gray-500 dark:text-gray-400">{card.objective}</p>
        {spec && <span title={spec} className="mt-2 inline-flex max-w-full items-center gap-1 rounded px-1.5 py-0.5 text-[10px] bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300">
          <FileText size={10} className="shrink-0" /><span className="truncate">{spec}</span>
        </span>}
      </button>
    </div>
  </div>;
}
