import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { change, labelState, type Item } from '@/services/workspace';
import { showErrorToast } from '@/lib/toastError';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';

const actions: Record<string, Record<string, string[]>> = {
  discovery: { draft: ['evaluate', 'cancel'], evaluate: ['revise', 'complete', 'cancel'], done: ['reopen'], cancelled: ['reopen'] },
  spec: { draft: ['evaluate', 'cancel'], evaluate: ['revise', 'start', 'cancel'], in_progress: ['complete', 'cancel'], done: ['reopen'], cancelled: ['reopen'] },
  card: { not_started: ['start', 'block', 'complete', 'cancel'], in_progress: ['block', 'complete', 'cancel'], blocked: ['resume', 'complete', 'cancel'], done: ['reopen'], cancelled: ['reopen'] },
};
const nextState: Record<string, string> = {
  evaluate: 'evaluate', revise: 'draft', start: 'in_progress', block: 'blocked', resume: 'in_progress', complete: 'done', cancel: 'cancelled',
};
export const stateColors: Record<string, string> = {
  draft: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
  evaluate: 'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300',
  in_progress: 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300',
  done: 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300',
  cancelled: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300',
};
const actionColor = 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300';

export function LifecycleActions({ item, onSaved, control = 'flow' }: { item: Item; onSaved: () => void; control?: 'flow' | 'status' }) {
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState('');
  const [reason, setReason] = useState('');
  const available = item.archived ? ['restore'] : [...(actions[item.entity_type]?.[item.state] ?? []), 'archive'];

  const destination = (action: string) => action === 'reopen' ? item.entity_type === 'discovery' ? 'draft' : 'in_progress' : nextState[action];
  async function run(action: string, explanation?: string) {
    setBusy(true);
    try {
      await change(item, action, explanation);
      setPending('');
      setReason('');
      onSaved();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }
  function choose(action: string) {
    if (action === 'block' || action === 'cancel') setPending(action);
    else if (action) void run(action);
  }

  return <>
    {control === 'status' ? <select value="" aria-label="Card status"
      disabled={busy} onChange={event => choose(event.target.value)}
      className="text-sm border border-gray-300 rounded px-2 py-1 bg-white dark:bg-gray-700 dark:border-gray-600 text-gray-900 dark:text-gray-100">
      <option value="">{item.archived ? 'Archived' : labelState(item.state)}</option>
      {available.map(action => <option key={action} value={action}>{labelState(destination(action) ?? action)}</option>)}
    </select> : <div className="px-6 py-2.5 border-b border-gray-100 dark:border-gray-700/50 flex items-center gap-2 flex-wrap">
      <span className="text-xs text-gray-500 dark:text-gray-400">Move to:</span>
      {available.map(action => <button key={action} type="button" disabled={busy} onClick={() => choose(action)}
        aria-label={labelState(action)}
        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium transition-colors hover:ring-2 hover:ring-offset-1 hover:ring-gray-300 dark:hover:ring-gray-600 disabled:opacity-50 ${stateColors[destination(action)] ?? actionColor}`}>
        <ChevronRight size={12} />{['revise', 'reopen', 'archive', 'restore'].includes(action) ? labelState(action) : labelState(destination(action))}
      </button>)}
    </div>}
    {pending && <EntityModal title={`${labelState(pending)} ${item.entity_type}`} onClose={() => { setPending(''); setReason(''); }}>
      <form onSubmit={event => { event.preventDefault(); if (reason.trim() && !busy) void run(pending, reason.trim()); }}>
        <div className="modal-body"><Field name="Reason *"><input required autoFocus className={fieldClass} value={reason} onChange={event => setReason(event.target.value)} /></Field></div>
        <div className="modal-footer">
          <button type="button" className="btn btn-secondary" onClick={() => { setPending(''); setReason(''); }}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={busy || !reason.trim()}>Confirm {pending}</button>
        </div>
      </form>
    </EntityModal>}
  </>;
}
