import { useId, useState, type FormEvent } from 'react';
import { BookOpen, ChevronRight, FileText, FlaskConical, GitBranch, Link2, MessageCircleQuestion } from 'lucide-react';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { AccessibleTabList, AccessibleTabPanel } from '@/components/shared/AccessibleTabs';
import { EditableField } from '@/components/shared/EditableField';
import { MarkdownContent } from '@/components/shared/MarkdownContent';
import { ResourcePanel } from '@/components/resources/KnowledgeWorkspace';
import { details, labelState, projectRef, read, save, useQuery, type Entity } from '@/services/workspace';
import { showErrorToast } from '@/lib/toastError';
import { LifecycleActions, stateColors } from './LifecycleActions';
import { ProgressMetrics } from './ProgressMetrics';
import { SpecStructure } from './SpecStructure';
import { Discussion } from './Discussion';
import { ReferencesPanel } from './ReferencesPanel';
import type { StageKind } from './StageList';

interface EditorProps {
  boardId: string;
  kind: StageKind;
  singular: string;
  item?: Entity;
  onClose: () => void;
  onSaved: () => void;
}

export function StageEditor({ item, kind, singular, boardId, onClose, onSaved }: EditorProps) {
  const tabId = useId();
  const [generation, setGeneration] = useState(0);
  const [tab, setTab] = useState('details');
  const query = useQuery(signal => item ? read(item, signal) : Promise.resolve(undefined), [item?.ref, generation]);
  const current = query.data ?? item;
  const refresh = () => {
    setGeneration(value => value + 1);
    onSaved();
  };
  const definitive = kind === 'spec';
  if (!current) return <EntityModal title={`New ${singular}`} onClose={onClose} variant="document-form">
    <StageForm boardId={boardId} kind={kind} onClose={onClose} onSaved={() => { onClose(); onSaved(); }} />
  </EntityModal>;

  const tabs = [
    { id: 'details', label: 'Details', icon: <FileText size={14} /> },
    ...(definitive ? [{ id: 'coverage', label: 'Coverage', icon: <GitBranch size={14} /> }] : []),
    { id: 'resources', label: 'Resources', icon: <BookOpen size={14} /> },
    ...(definitive ? [
      { id: 'requirements', label: 'Requirements & Decisions', icon: <FileText size={14} /> },
      { id: 'tests', label: 'Tests & Verifications', icon: <FlaskConical size={14} /> },
    ] : []),
    { id: 'qa', label: 'Q&A', icon: <MessageCircleQuestion size={14} /> },
    ...(definitive ? [{ id: 'references', label: 'References', icon: <Link2 size={14} /> }] : []),
  ];
  const status = <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium ${stateColors[current.state] ?? stateColors.draft}`}>
    {current.archived ? 'Archived' : labelState(current.state)}
  </span>;
  return <EntityModal title={current.title} badge={status} onClose={onClose} onRefresh={refresh} loading={query.loading} variant="document"
    closeLabel={`Close ${singular.toLowerCase()}`}>
    <LifecycleActions item={current} onSaved={refresh} />
    {current.source_id && <DiscoverySource item={current} />}
    <AccessibleTabList idBase={tabId} ariaLabel={`${singular} sections`} items={tabs} value={tab} onValueChange={setTab} className="px-6 pt-3 scrollbar-hide" />
    <div className="flex-1 min-h-0 overflow-y-auto px-6 py-4">
      {definitive && <div className="mb-4"><ProgressMetrics key={current.revision} item={current} revisionKey={generation} /></div>}
      {query.error && <p className="text-red-600" role="alert">{query.error}</p>}
      <AccessibleTabPanel idBase={tabId} tabId={tab} value={tab} className="space-y-4 outline-none">
        {tab === 'details' && <StageDetails item={current} kind={kind} onSaved={refresh} />}
        {tab === 'resources' && <ResourcePanel owner={current} />}
        {tab === 'requirements' && <SpecStructure spec={current} type="requirements" onSaved={refresh} />}
        {tab === 'tests' && <SpecStructure spec={current} type="scenarios" onSaved={refresh} />}
        {tab === 'qa' && <Discussion subject={current} />}
        {tab === 'references' && <ReferencesPanel subject={current} onSaved={refresh} />}
      </AccessibleTabPanel>
    </div>
  </EntityModal>;
}

function StageDetails({ item, kind, onSaved }: { item: Entity; kind: StageKind; onSaved: () => void }) {
  const spec = kind === 'spec';
  const locked = item.archived || ['evaluate', 'done', 'cancelled'].includes(item.state);
  const fields = spec
    ? [{ key: 'purpose', label: 'Description' }, { key: 'scope', label: 'Scope' }]
    : [{ key: 'problem', label: 'Problem' }, { key: 'approach', label: 'Approach' }, { key: 'scope', label: 'Scope' }];
  async function edit(key: string, value: string) {
    const body = spec
      ? { purpose: item.purpose, scope: item.scope, delivery_context: item.delivery_context }
      : { kind, problem: item.problem, approach: item.approach || null, scope: item.scope || null };
    await save(spec ? 'spec' : 'discovery', { ...body, project_id: item.project_id, id: item.id, expected_revision: item.revision, title: item.title, [key]: value.trim() || null });
    onSaved();
  }

  return <div className="space-y-5">
    <div>
      <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-1">Title</h4>
      <EditableField value={item.title} disabled={locked} onSave={value => edit('title', value)} />
    </div>
    {fields.map(({ key, label }) => <div key={key}>
      <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-1">{label}</h4>
      <EditableField multiline value={item[key as 'purpose' | 'scope' | 'problem' | 'approach'] ?? ''} placeholder={`Add ${label.toLowerCase()}…`}
        disabled={locked} onSave={value => edit(key, value)} renderView={value => <MarkdownContent content={value} />} />
    </div>)}
    {spec && <div>
      <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-1">Delivery context</h4>
      <p className="text-sm">{labelState(item.delivery_context ?? '')}</p>
    </div>}
  </div>;
}

function DiscoverySource({ item }: { item: Entity }) {
  const source = useQuery(signal => details(projectRef(item.project_id), 'discoveries', signal), [item.project_id, item.source_id]);
  const parent = source.data?.find(row => row.id === item.source_id);
  if (!parent) return null;
  return <div className="px-6 py-2 border-b border-gray-100 dark:border-gray-700/50 flex items-center gap-1.5 text-xs text-gray-500 dark:text-gray-400">
    <span className="text-gray-400">From:</span><ChevronRight size={12} className="text-gray-300" />
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-700 dark:bg-amber-900/20 dark:text-amber-300">{parent.title}</span>
  </div>;
}

function StageForm({ boardId, kind, onSaved, onClose }: Omit<EditorProps, 'singular' | 'item'>) {
  const [saving, setSaving] = useState(false);
  const definitive = kind === 'spec';
  const query = useQuery(async signal => kind === 'ideation' ? [] : (await details(projectRef(boardId), 'discoveries', signal)).filter(row => !row.archived
    && (kind === 'refinement' ? row.kind === 'ideation' : row.kind === 'refinement' || row.kind === 'ideation')), [boardId, kind]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const values = Object.fromEntries([...new FormData(event.currentTarget)].map(([key, value]) => [key, String(value).trim()]));
    const source = values.source_id;
    delete values.source_id;
    setSaving(true);
    try {
      await save(definitive ? 'spec' : 'discovery', {
        project_id: boardId, ...values,
        ...(!definitive && { kind, scope: values.scope || null, approach: values.approach || null }),
        ...(source ? { source_id: source } : {}),
      });
      onSaved();
    } catch (error) {
      showErrorToast(error);
    } finally {
      setSaving(false);
    }
  }

  return <form onSubmit={submit} className="flex min-h-0 flex-1 flex-col">
    <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
      {definitive && <Field name="Delivery context *">
        <select className="input w-full" name="delivery_context" defaultValue="" required>
          <option value="">Select delivery context</option>
          <option value="brownfield">Existing system (brownfield)</option>
          <option value="greenfield">New system (greenfield)</option>
          <option value="hybrid">New and existing system (hybrid)</option>
        </select>
      </Field>}
      <Field name="Title *"><input className={fieldClass + ' text-sm'} name="title" required autoFocus placeholder={definitive ? 'What needs to be built?' : undefined} /></Field>
      <Field name={definitive ? 'Description *' : 'Problem *'}><textarea className={fieldClass + ' text-sm'} name={definitive ? 'purpose' : 'problem'} rows={2} required placeholder="High-level summary..." /></Field>
      {!definitive && <Field name="Approach"><textarea className={fieldClass + ' text-sm'} name="approach" rows={3} /></Field>}
      <Field name={definitive ? 'Scope *' : 'Scope'}><textarea className={fieldClass + ' text-sm'} name="scope" rows={2} required={definitive} /></Field>
      {kind !== 'ideation' && <Field name={definitive ? 'Source discovery' : 'Source ideation'}>
        <select className={fieldClass} name="source_id" defaultValue=""><option value="">None</option>
          {query.data?.map(row => <option key={row.id} value={row.id}>{row.title}</option>)}
        </select>
      </Field>}
    </div>
    <div className="modal-footer">
      <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
      <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Creating...' : 'Create'}</button>
    </div>
  </form>;
}
