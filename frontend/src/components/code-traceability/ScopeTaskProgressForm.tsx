import { useRef, useState } from 'react';
import { useDashboardApi } from '@/services/api';
import type { ScopeProgress, TaskProgressUpdate } from '@/types/scope-progress';

type ResultStatus = NonNullable<TaskProgressUpdate['criterion_results']>[number]['status'];

export function ScopeTaskProgressForm({ scope, ready, onSaved, onCancel }: {
  scope: ScopeProgress & { card_id: string }; ready: boolean; onSaved: () => void; onCancel: () => void;
}) {
  const api = useDashboardApi();
  const [summary, setSummary] = useState('');
  const [remaining, setRemaining] = useState('');
  const [materialChange, setMaterialChange] = useState(false);
  const [results, setResults] = useState<Record<string, ResultStatus | ''>>({});
  const [basis, setBasis] = useState({ revision: scope.revision, specRevision: scope.spec_revision });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const pending = useRef(false);
  const retry = useRef<{ payload: string; id: string }>();
  const changed = basis.revision !== scope.revision || basis.specRevision !== scope.spec_revision;
  const criteria = scope.items.filter(item => item.kind === 'criterion' && !['ambiguous', 'unassigned'].includes(item.status));
  const removedSelection = Object.keys(results).some(id => results[id] && !criteria.some(item => item.id === id));
  const canSave = ready && !saving && !changed && !removedSelection && summary.trim() && remaining.trim();

  async function save() {
    if (!canSave || pending.current) return;
    const criterionResults = Object.entries(results).flatMap(([criterion_id, status]) => status ? [{ criterion_id, status }] : []);
    const input: Omit<TaskProgressUpdate, 'request_id'> = {
      expected_revision: basis.revision, expected_spec_revision: basis.specRevision,
      summary: summary.trim(),
      checkpoint: {
        material_change: materialChange ? 'unknown' : 'none',
        source_state: { workspace_state: 'unknown', recoverability: 'unknown' },
        remaining: remaining.trim(),
      },
      ...(criterionResults.length ? { criterion_results: criterionResults } : {}),
    };
    const payload = JSON.stringify(input);
    if (retry.current?.payload !== payload) retry.current = { payload, id: crypto.randomUUID() };
    pending.current = true;
    setSaving(true);
    setError('');
    try {
      await api.reportTaskProgress(scope.board_id, scope.card_id, { ...input, request_id: retry.current.id });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The progress update could not be saved.');
    } finally {
      pending.current = false;
      setSaving(false);
    }
  }

  return <form aria-label="Task progress update" className="space-y-3 rounded-lg border border-gray-200 p-3 dark:border-gray-700"
    onSubmit={event => { event.preventDefault(); void save(); }}>
    <fieldset disabled={saving} className="space-y-3">
      <label className="block">What changed?
        <textarea className="input mt-1 w-full" rows={3} maxLength={20000} required value={summary} onChange={event => setSummary(event.target.value)} />
      </label>
      <label className="block">What remains?
        <textarea className="input mt-1 w-full" rows={2} maxLength={8000} required value={remaining} onChange={event => setRemaining(event.target.value)} />
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={materialChange} onChange={event => setMaterialChange(event.target.checked)} />
        This update includes changes to the implementation
      </label>
      {criteria.length > 0 && <fieldset className="space-y-2">
        <legend className="font-medium">Criterion results to update</legend>
        {criteria.map(criterion => <label className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-100 py-1 dark:border-gray-800" key={criterion.id}>
          <span className="min-w-0 flex-1 break-words text-xs">{criterion.label}</span>
          <select className="input min-w-36" value={results[criterion.id] ?? ''} onChange={event => {
            const status = event.target.value as ResultStatus | '';
            setResults(previous => ({ ...previous, [criterion.id]: status }));
          }}>
            <option value="">Keep {criterion.status}</option>
            <option value="done">Implemented</option>
            <option value="pending">Pending</option>
            <option value="blocked">Blocked</option>
          </select>
        </label>)}
      </fieldset>}
    </fieldset>
    {error && <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>}
    {(changed || removedSelection) && <div role="status" className="space-y-1">
      <p>The Task has changed. Review the current criteria before saving.</p>
      <button className="btn btn-secondary" type="button" disabled={!ready || saving} onClick={() => {
        setBasis({ revision: scope.revision, specRevision: scope.spec_revision });
        setResults(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => criteria.some(item => item.id === id))));
      }}>Use current Task revision</button>
    </div>}
    <div className="flex gap-2">
      <button type="submit" className="btn btn-primary" disabled={!canSave}>{saving ? 'Saving…' : 'Save progress'}</button>
      <button type="button" className="btn btn-secondary" disabled={saving} onClick={onCancel}>Cancel</button>
    </div>
  </form>;
}
