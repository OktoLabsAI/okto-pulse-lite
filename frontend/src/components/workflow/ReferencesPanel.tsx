import { useState, type FormEvent } from 'react';
import { Link2, Plus } from 'lucide-react';
import { Field, fieldClass } from '@/components/shared/EntityModal';
import { call, details, labelState, projectRef, useQuery, type Entity } from '@/services/workspace';
import { showErrorToast } from '@/lib/toastError';

export function ReferencesPanel({ subject, onSaved }: { subject: Entity; onSaved: () => void }) {
  const [generation, setGeneration] = useState(0);
  const [creating, setCreating] = useState(false);
  const [type, setType] = useState('depends_on');
  const [busy, setBusy] = useState(false);
  const scope = projectRef(subject.project_id);
  const query = useQuery(async signal => {
    const [links, specs, cards, criteria, resources] = await Promise.all([
      details(scope, 'relations', signal), details(scope, 'specs', signal),
      details(scope, 'cards', signal), details(scope, 'criteria', signal), details(scope, 'resources', signal),
    ]);
    return {
      links: links.filter(row => row.state === 'active' && (row.source_ref === subject.ref || row.target_ref === subject.ref)),
      peers: subject.entity_type === 'spec' ? specs : cards,
      criteria: criteria.filter(row => row.spec_id === subject.spec_id),
      resources,
      names: new Map([...specs, ...cards, ...criteria, ...resources].map(row => [row.ref, row.statement ?? row.title])),
    };
  }, [subject.ref, generation]);
  const eligible = (type === 'corrects' ? query.data?.criteria : type === 'uses_resource' ? query.data?.resources : query.data?.peers)
    ?.filter(row => row.id !== subject.id && !row.archived && ['active', 'in_progress', 'not_started', 'draft', 'done'].includes(row.state)) ?? [];
  const editable = !subject.archived && !['cancelled', 'done', 'evaluate'].includes(subject.state);

  function refresh() {
    setGeneration(current => current + 1);
    onSaved();
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await call('relation_save', { project_id: subject.project_id, source_ref: subject.ref, relation: type, target_ref: fields.get('target') });
      setCreating(false);
      refresh();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }
  async function retire(link: Entity) {
    setBusy(true);
    try {
      await call('retire', { project_id: subject.project_id, target_type: 'relation', target_id: link.id,
        expected_revision: link.revision, reason: 'Removed from references' });
      refresh();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  return <div className="space-y-3">
    {query.error && <p className="text-sm text-red-600" role="alert">{query.error}</p>}
    {query.data && !query.data.links.length && <p className="text-sm text-gray-500">No references yet</p>}
    {query.data?.links.map(link => {
      const isOutgoing = link.source_ref === subject.ref;
      const ref = (isOutgoing ? link.target_ref : link.source_ref) ?? '';
      const name = query.data?.names.get(ref.split('/revisions/')[0]) ?? ref;
      return <div key={link.id} className="flex items-center gap-2 rounded-lg border border-gray-200 p-3 dark:border-gray-700">
        <Link2 size={14} className="shrink-0 text-violet-500" />
        <span className="flex-1 truncate text-sm" title={ref}>{name}</span>
        <span className="text-xs text-gray-500">{labelState(link.relation ?? '')}</span>
        {isOutgoing && editable && <button className="btn btn-secondary text-xs" disabled={busy} onClick={() => void retire(link)}>Unlink</button>}
      </div>;
    })}
    {editable && !creating && <button className="btn btn-secondary flex items-center gap-1 text-xs" onClick={() => setCreating(true)}>
      <Plus size={14} />Add reference
    </button>}
    {creating && <form className="space-y-3 rounded-lg border border-gray-200 p-3 dark:border-gray-700" onSubmit={submit}>
      <Field name="Relation"><select className={fieldClass} value={type} onChange={event => setType(event.target.value)}>
        <option value="depends_on">Depends on</option><option value="uses_resource">Uses resource</option>
        {subject.kind === 'bug' && <option value="corrects">Corrects</option>}
      </select></Field>
      <Field name="Reference"><select key={type} className={fieldClass} name="target" defaultValue="" required>
        <option value="">Select a reference</option>
        {eligible.map(row => <option key={row.id} value={type === 'uses_resource' ? `${row.ref}/revisions/${row.content_revision}` : row.ref}>
          {row.statement ?? row.title}{type === 'uses_resource' ? ` · v${row.content_revision}` : ''}
        </option>)}
      </select></Field>
      <div className="flex gap-2"><button type="button" className="btn btn-secondary text-xs" onClick={() => setCreating(false)}>Cancel</button>
        <button type="submit" disabled={busy || !eligible.length} className="btn btn-primary text-xs">Link</button></div>
    </form>}
  </div>;
}
