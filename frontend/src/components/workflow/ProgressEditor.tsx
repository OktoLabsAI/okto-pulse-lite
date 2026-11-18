import { useState, type FormEvent } from 'react';
import { call, details, labelState, projectRef, useQuery, type Entity } from '@/services/workspace';
import { Field, fieldClass } from '@/components/shared/EntityModal';
import { showErrorToast } from '@/lib/toastError';

export function ProgressEditor({ card, onSaved }: { card: Entity; onSaved: () => void }) {
  const [saving, setSaving] = useState(false);
  const query = useQuery(async signal => {
    const specRef = projectRef(card.project_id) + '/specs/' + card.spec_id;
    const [criteria, scenarios, reports, relations] = await Promise.all([
      details(specRef, 'criteria', signal), details(specRef, 'scenarios', signal),
      details(card.ref, 'progress', signal), details(projectRef(card.project_id), 'relations', signal),
    ]);
    const corrected = new Set(relations.filter(link => link.relation === 'corrects' && link.state === 'active' && link.source_ref === card.ref).map(link => link.target_ref));
    const owned = criteria.filter(item => item.state === 'active' && (item.card_id === card.id || corrected.has(item.ref)));
    const ids = new Set(owned.map(item => item.id));
    return { criteria: owned, scenarios: scenarios.filter(item => item.state === 'active' && item.criterion_ids?.some(id => ids.has(id))), reports };
  }, [card.ref, card.revision]);
  const editable = !card.archived && card.state !== 'cancelled';

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editable || saving || !query.data) return;
    const values = new FormData(event.currentTarget);
    const implementation = query.data.criteria.flatMap(item => {
      const status = values.get(item.id);
      return status ? [{ criterion_id: item.id, status }] : [];
    });
    const validation = query.data.scenarios.flatMap(item => {
      const status = values.get(item.id);
      return status ? [{ scenario_id: item.id, status }] : [];
    });
    const summary = String(values.get('summary') ?? '').trim();
    if (!summary && !implementation.length && !validation.length) return;
    setSaving(true);
    try {
      await call('report_progress', { project_id: card.project_id, card_id: card.id, expected_revision: card.revision, implementation, validation, ...(summary ? { summary } : {}) });
      onSaved();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setSaving(false);
    }
  }

  return <div className="modal-body space-y-4">
    {query.error && <p role="alert" className="text-red-600">{query.error}</p>}
    {query.data && <form onSubmit={submit} className="space-y-4">
      <p className="text-xs text-gray-500">Recorded results · Workflow status {labelState(card.state)}</p>
      {[
        { title: 'Implementation', items: query.data.criteria, key: 'implementation_status', states: ['not_started', 'in_progress', 'done'] },
        { title: 'Validation', items: query.data.scenarios, key: 'validation_status', states: ['not_run', 'passed', 'failed', 'blocked'] },
      ].map(({ title, items, key, states }) => <section key={title} className="space-y-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {!items.length && <p className="text-xs text-gray-500">No items defined</p>}
        {items.map(item => <Field key={item.id} name={item.statement ?? item.title}>
          <select name={item.id} className={fieldClass} disabled={!editable || key === 'implementation_status' && card.state === 'done'}>
            <option value="">Recorded: {labelState((key === 'implementation_status' ? item.implementation_status : item.validation_status) ?? 'not_run')}</option>
            {states.map(state => <option key={state} value={state}>{labelState(state)}</option>)}
          </select>
        </Field>)}
      </section>)}
      {editable && <>
        <Field name="Summary"><textarea className={fieldClass} name="summary" rows={3} /></Field>
        <button type="submit" className="btn btn-primary" disabled={saving}>Record progress</button>
      </>}
    </form>}
    <section className="space-y-2">
      <h3 className="text-sm font-semibold">History</h3>
      {query.data?.reports.length ? query.data.reports.map(report => <div key={report.id} className="rounded-lg border border-gray-200 p-3 text-sm dark:border-gray-700">
        <p>{report.summary || 'Progress recorded'}</p>
        <p className="text-xs text-gray-500">{report.source} · {report.created_at && new Date(report.created_at).toLocaleString()}</p>
      </div>) : <p className="text-xs text-gray-500">No results recorded</p>}
    </section>
  </div>;
}
