import { useId, useState, type FormEvent } from 'react';
import { AccessibleTabList } from '@/components/shared/AccessibleTabs';
import { call, details, labelState, type Entity, useQuery, save } from '@/services/workspace';
import { Field, fieldClass } from '@/components/shared/EntityModal';
import { showErrorToast } from '@/lib/toastError';

type Kind = 'requirement' | 'criterion' | 'scenario' | 'decision';
const requirementKinds = [
  { id: 'functional', label: 'Functional' }, { id: 'business_rule', label: 'Business' },
  { id: 'integration', label: 'Integration' }, { id: 'observability', label: 'Observability' },
  { id: 'technical', label: 'Technical' }, { id: 'decisions', label: 'Decisions' },
];
const verificationKinds = [{ id: 'tests', label: 'Tests' }, { id: 'criteria', label: 'AC' }];

export function SpecStructure({ spec, type, onSaved }: { spec: Entity; type: 'requirements' | 'scenarios'; onSaved: () => void }) {
  const [form, setForm] = useState<{ kind: Kind; item?: Entity; requirement?: string }>();
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const tabId = useId();
  const [section, setSection] = useState(type === 'requirements' ? 'functional' : 'tests');
  const query = useQuery(signal => Promise.all([
    details(spec.ref, 'requirements', signal), details(spec.ref, 'criteria', signal),
    details(spec.ref, 'scenarios', signal), details(spec.ref, 'cards', signal), details(spec.ref, 'decisions', signal),
  ]), [spec.ref, revision]);
  const [requirements, criteria, scenarios, cards, decisions] = query.data ?? [[], [], [], [], []];
  const editable = !spec.archived && (spec.state === 'draft' || spec.state === 'in_progress');

  function refresh() {
    setForm(undefined);
    setRevision(value => value + 1);
    onSaved();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form || busy) return;
    const values = new FormData(event.currentTarget);
    const params = Object.fromEntries([...values].map(([key, value]) => [key, String(value).trim()]));
    const { card, requirement_id, ...fields } = params;
    delete fields.criterion_ids;
    setBusy(true);
    try {
      const { entity } = await save(form.kind, {
        project_id: spec.project_id, ...fields,
        ...(form.kind === 'criterion' ? { requirement_id: form.requirement ?? requirement_id } : { spec_id: spec.id }),
        ...(form.kind === 'scenario' && { criterion_ids: values.getAll('criterion_ids') }),
        ...(form.item && { id: form.item.id, expected_revision: form.item.revision }),
      });
      if (card) {
        await call('relation_save', { project_id: spec.project_id, source_ref: card,
          target_ref: entity.ref, relation: 'implements' });
      }
      refresh();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  async function retire(item: Entity) {
    if (!window.confirm(`Retire this ${item.entity_type}? It will leave the active scope and remain in history.`)) return;
    try {
      await call('retire', { project_id: item.project_id, target_type: item.entity_type, target_id: item.id, expected_revision: item.revision, reason: 'Retired from the specification scope' });
      refresh();
    } catch (error) {
      showErrorToast(error);
    }
  }

  function row(item: Entity, kind: Kind, requirement?: string) {
    return <div key={item.id} className="flex items-start justify-between gap-3 py-2 text-sm">
      <div><p>{item.statement ?? item.title}</p><span className="text-xs text-gray-500">
        {item.validation_status ? labelState(item.validation_status) : item.implementation_status ? labelState(item.implementation_status) : labelState(item.kind ?? item.state)}
      </span></div>
      {editable && item.state !== 'retired' && <div className="flex gap-2">
        <button className="btn btn-secondary text-xs" onClick={() => setForm({ kind, item, requirement })}>Edit</button>
        <button className="btn btn-secondary text-xs" onClick={() => void retire(item)}>Retire</button>
      </div>}
    </div>;
  }

  return <div className="modal-body space-y-3">
    {query.error && <p role="alert" className="text-red-600">{query.error}</p>}
    <AccessibleTabList idBase={tabId} ariaLabel={type === 'requirements' ? 'Requirements and decisions sections' : 'Tests and verifications sections'}
      items={type === 'requirements' ? requirementKinds : verificationKinds} value={section} variant="secondary"
      onValueChange={value => { setSection(value); setForm(undefined); }} />
    {section === 'decisions' ? <>
      {editable && <button className="btn btn-primary text-sm" onClick={() => setForm({ kind: 'decision' })}>New Decision</button>}
      {!decisions.length && <p className="text-sm text-gray-500">No decisions yet</p>}
      {decisions.map(item => row(item, 'decision'))}
    </> : type === 'requirements' ? <>
      {editable && <button className="btn btn-primary text-sm" onClick={() => setForm({ kind: 'requirement' })}>New Requirement</button>}
      {!requirements.some(item => item.kind === section) && <p className="text-sm text-gray-500">No requirements yet</p>}
      {requirements.filter(item => item.kind === section).map(item => <section key={item.id} className="rounded-lg border border-gray-200 p-3 dark:border-gray-700">
        {row(item, 'requirement')}
        <div className="ml-4 border-l border-gray-200 pl-3 dark:border-gray-700">
          {criteria.filter(child => child.requirement_id === item.id).map(child => row(child, 'criterion', item.id))}
          {editable && item.state !== 'retired' && <button className="btn btn-secondary text-xs" onClick={() => setForm({ kind: 'criterion', requirement: item.id })}>Add criterion</button>}
        </div>
      </section>)}
    </> : section === 'criteria' ? <>
      {editable && <button className="btn btn-primary text-sm" onClick={() => setForm({ kind: 'criterion' })}>New acceptance criterion</button>}
      {!criteria.length && <p className="text-sm text-gray-500">No criteria yet</p>}
      {criteria.map(item => row(item, 'criterion', item.requirement_id))}
    </> : <>
      {editable && <button className="btn btn-primary text-sm" onClick={() => setForm({ kind: 'scenario' })}>New Scenario</button>}
      {!scenarios.length && <p className="text-sm text-gray-500">No scenarios yet</p>}
      {scenarios.map(item => row(item, 'scenario'))}
    </>}
    {form && <form key={form.item?.id ?? form.kind + (form.requirement ?? '')} onSubmit={submit} className="space-y-3 rounded-lg border border-gray-200 p-4 dark:border-gray-700">
      <h3 className="font-semibold">{form.item ? 'Edit' : 'New'} {labelState(form.kind)}</h3>
      {form.kind === 'requirement' && <input type="hidden" name="kind" value={section} />}
      {form.kind === 'criterion' && !form.requirement && <Field name="Requirement *">
        <select name="requirement_id" required className={fieldClass} defaultValue=""><option value="">Select a requirement</option>
          {requirements.filter(item => item.state === 'active').map(item => <option value={item.id} key={item.id}>{item.statement}</option>)}
        </select>
      </Field>}
      {form.kind === 'decision' ? <>
        <Field name="Title *"><input className={fieldClass} name="title" required defaultValue={form.item?.title} /></Field>
        <Field name="Choice *"><textarea className={fieldClass} name="choice" required defaultValue={form.item?.choice} /></Field>
        <Field name="Rationale *"><textarea className={fieldClass} name="rationale" required defaultValue={form.item?.rationale} /></Field>
      </> : form.kind !== 'scenario' ? <Field name="Statement *"><textarea name="statement" required className={fieldClass} defaultValue={form.item?.statement} rows={3} /></Field>
        : <>
          <Field name="Title *"><input className={fieldClass} name="title" required defaultValue={form.item?.title} /></Field>
          <Field name="Criteria *"><select name="criterion_ids" multiple required className={fieldClass} defaultValue={form.item?.criterion_ids}>
            {criteria.filter(item => item.state !== 'retired').map(item => <option key={item.id} value={item.id}>{item.statement}</option>)}
          </select></Field>
          {(['given', 'when', 'then'] as const).map(key => <Field key={key} name={labelState(key) + ' *'}><textarea name={key} required className={fieldClass} defaultValue={form.item?.[key]} /></Field>)}
          <Field name="Method"><select className={fieldClass} name="method" defaultValue={form.item?.method}><option value="automated">Automated</option><option value="inspection">Inspection</option></select></Field>
        </>}
      {form.kind === 'criterion' && <Field name="Responsible Card"><select className={fieldClass} name="card">
        <option value="">Select a card</option>
        {cards.filter(item => !item.archived && item.state !== 'cancelled').map(item => <option key={item.id} value={item.ref}>{item.title}</option>)}
      </select></Field>}
      <div className="flex gap-2">
        <button type="button" className="btn btn-secondary" onClick={() => setForm(undefined)}>Cancel</button>
        <button type="submit" className="btn btn-primary" disabled={busy}>Save</button>
      </div>
    </form>}
  </div>;
}
