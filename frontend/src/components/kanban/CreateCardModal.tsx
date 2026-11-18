import { useState, type FormEvent } from 'react';
import { Bug } from 'lucide-react';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { labelState, save, type Item } from '@/services/workspace';
import { showErrorToast } from '@/lib/toastError';

interface Props { boardId: string; specs: Item[]; onClose: () => void; onSaved: () => void }
const toggleIdle = 'bg-white border-gray-300 text-gray-600 dark:bg-gray-700 dark:border-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-600';
const toggleTask = 'bg-blue-50 border-blue-300 text-blue-700 dark:bg-blue-900/30 dark:border-blue-600 dark:text-blue-300';
const toggleBug = 'bg-red-50 border-red-300 text-red-700 dark:bg-red-900/30 dark:border-red-600 dark:text-red-300';

export function CreateCardModal({ boardId, specs, onClose, onSaved }: Props) {
  const [kind, setKind] = useState('task');
  const [busy, setBusy] = useState(false);
  const eligible = specs.filter(spec => !spec.archived && ['draft', 'in_progress'].includes(spec.state));
  const close = () => { if (!busy) onClose(); };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values = new FormData(event.currentTarget);
    const field = (name: string) => String(values.get(name) ?? '').trim();
    setBusy(true);
    try {
      await save('card', { project_id: boardId, spec_id: field('spec'), title: field('title'), objective: field('objective'), kind,
        ...(kind === 'bug' && { defect: { observed: field('observed'), expected: field('expected'), reproduce: field('reproduce') } }),
      });
      onSaved();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  return <EntityModal title="New Card" onClose={close} closeLabel="Close new card dialog">
    <form onSubmit={submit} className="flex flex-col min-h-0 flex-1">
      <div className="modal-body space-y-4 overflow-y-auto flex-1">
        <div>
          <p className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Type</p>
          <div className="flex gap-2" role="group" aria-label="Type">
            <button type="button" onClick={() => setKind('task')} aria-pressed={kind === 'task'}
              className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium border transition-colors ${kind === 'task' ? toggleTask : toggleIdle}`}>Task</button>
            <button type="button" onClick={() => setKind('bug')} aria-pressed={kind === 'bug'}
              className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium border transition-colors inline-flex items-center justify-center gap-1.5 ${kind === 'bug' ? toggleBug : toggleIdle}`}>
              <Bug size={14} />Bug
            </button>
          </div>
        </div>
        <Field name="Spec *"><select className={fieldClass} name="spec" required defaultValue="">
          <option value="">Select a spec...</option>
          {eligible.map(spec => <option key={spec.id} value={spec.id}>{spec.title} ({labelState(spec.state)})</option>)}
        </select></Field>
        {!eligible.length && <p className="text-sm text-gray-500">Create a specification before adding cards.</p>}
        <Field name="Title *"><input className={fieldClass} name="title" required autoFocus placeholder="Card title" /></Field>
        <Field name="Description *"><textarea className={fieldClass} name="objective" rows={4} required /></Field>
        {kind === 'bug' && <div className="space-y-3">
          <Field name="Observed behavior *"><textarea name="observed" className={fieldClass} required /></Field>
          <Field name="Expected behavior *"><textarea name="expected" className={fieldClass} required /></Field>
          <Field name="Steps to reproduce *"><textarea name="reproduce" className={fieldClass} required /></Field>
        </div>}
      </div>
      <div className="modal-footer">
        <button type="button" className="btn btn-secondary" onClick={close}>Cancel</button>
        <button type="submit" className="btn btn-primary" disabled={busy || !eligible.length}>{busy ? 'Creating...' : 'Create Card'}</button>
      </div>
    </form>
  </EntityModal>;
}
