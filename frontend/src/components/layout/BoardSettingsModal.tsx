import { useState, type FormEvent } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { PulseLoader } from '@/components/shared/PulseLoader';
import { read, save, useQuery, type Entity, type Item } from '@/services/workspace';
import { LifecycleActions } from '@/components/workflow/LifecycleActions';
import { showErrorToast } from '@/lib/toastError';

export function BoardSettingsModal({ board, onClose, onSaved }: { board: Item; onClose: () => void; onSaved: () => void }) {
  const query = useQuery(signal => read(board, signal), [board.id, board.revision]);
  return <EntityModal title="Board" onClose={onClose} variant="workspace" closeLabel="Close board settings">
    {query.error ? <p role="alert" className="modal-body text-red-600">{query.error}</p>
      : query.data ? <BoardConfig key={query.data.revision} board={query.data} onClose={onClose} onSaved={onSaved} />
        : <PulseLoader size="sm" label="Loading board..." />}
  </EntityModal>;
}

function BoardConfig({ board, onClose, onSaved }: { board: Entity; onClose: () => void; onSaved: () => void }) {
  const [rules, setRules] = useState(board.rules ?? []);
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await save('project', { id: board.id, expected_revision: board.revision,
        name: String(form.get('name')).trim(), purpose: String(form.get('purpose')).trim(),
        repository_paths: [...new Set(String(form.get('paths')).split('\n').map(path => path.trim()).filter(Boolean))],
        rules: rules.map(rule => ({ ...rule, statement: rule.statement.trim() })).filter(rule => rule.statement),
      });
      onSaved();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <form className="flex flex-col min-h-0 flex-1" onSubmit={submit}>
      <div className="modal-body space-y-4 bg-gray-50/70 dark:bg-gray-950/30">
        <Field name="Name *"><input required name="name" className={fieldClass} defaultValue={board.name} /></Field>
        <Field name="Description *"><textarea required name="purpose" rows={3} className={fieldClass} defaultValue={board.purpose} /></Field>
        <Field name="Repository paths"><textarea name="paths" rows={3} className={fieldClass} defaultValue={board.repository_paths?.join('\n')} /></Field>
        <section className="space-y-2">
          <div className="flex items-center justify-between"><h3 className="text-sm font-semibold">Rules</h3>
            <button type="button" className="btn btn-secondary flex gap-1 items-center text-xs" disabled={rules.length >= 8}
              onClick={() => setRules(current => [...current, { level: 'advisory', statement: '' }])}><Plus size={14} />Add rule</button>
          </div>
          {rules.map((rule, index) => <div key={index} className="flex flex-wrap items-center gap-2">
            <textarea aria-label={`Rule ${index + 1}`} required maxLength={1500} className={fieldClass + ' flex-1'} rows={2} value={rule.statement}
              onChange={event => setRules(current => current.map((entry, at) => at === index ? { ...entry, statement: event.target.value } : entry))} />
            <select aria-label={`Level of rule ${index + 1}`} className="btn btn-secondary text-xs" value={rule.level}
              onChange={event => setRules(current => current.map((entry, at) => at === index ? { ...entry, level: event.target.value } : entry))}>
              <option value="required">Required</option><option value="advisory">Advisory</option>
            </select>
            <button type="button" aria-label={`Remove rule ${index + 1}`} className="p-1 text-gray-400 hover:text-red-500"
              onClick={() => setRules(current => current.filter((_, at) => at !== index))}><Trash2 size={16} /></button>
          </div>)}
        </section>
      </div>
      <div className="shrink-0 modal-footer">
        <button type="button" className="btn btn-secondary" onClick={onClose}>Close</button>
        <button type="submit" className="btn btn-primary" disabled={busy}>Save changes</button>
      </div>
    </form>
    <LifecycleActions item={board} onSaved={() => { onSaved(); onClose(); }} />
  </>;
}
