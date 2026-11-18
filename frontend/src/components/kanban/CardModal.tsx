import { useId, useState } from 'react';
import { Bug, FileText, Layers, Link, MessageCircleQuestion, Shield } from 'lucide-react';
import { EntityModal } from '@/components/shared/EntityModal';
import { AccessibleTabList, AccessibleTabPanel } from '@/components/shared/AccessibleTabs';
import { EditableField } from '@/components/shared/EditableField';
import { MarkdownContent } from '@/components/shared/MarkdownContent';
import { read, save, useQuery, type Entity, type Item } from '@/services/workspace';
import { LifecycleActions } from '@/components/workflow/LifecycleActions';
import { ProgressMetrics } from '@/components/workflow/ProgressMetrics';
import { ProgressEditor } from '@/components/workflow/ProgressEditor';
import { Discussion } from '@/components/workflow/Discussion';
import { StageEditor } from '@/components/workflow/StageEditor';
import { ReferencesPanel } from '@/components/workflow/ReferencesPanel';
import { ResourcePanel } from '@/components/resources/KnowledgeWorkspace';

const tabs = [
  { id: 'details', label: 'Details', icon: <FileText size={14} /> },
  { id: 'progress', label: 'Progress', icon: <Shield size={14} /> },
  { id: 'resources', label: 'Resources', icon: <Layers size={14} /> },
  { id: 'qa', label: 'Q&A', icon: <MessageCircleQuestion size={14} /> },
  { id: 'references', label: 'References', icon: <Link size={14} /> },
];

export function CardModal({ card, specs, onClose, onSaved }: { card: Entity; specs: Item[]; onClose: () => void; onSaved: () => void }) {
  const tabId = useId();
  const [generation, setGeneration] = useState(0);
  const [active, setActive] = useState('details');
  const [viewingSpec, setViewingSpec] = useState(false);
  const query = useQuery(signal => read(card, signal), [card.ref, generation]);
  const item = query.data ?? card;
  const spec = specs.find(row => row.id === item.spec_id);
  const editable = !item.archived && !['done', 'cancelled'].includes(item.state) && ['draft', 'in_progress'].includes(spec?.state ?? '');
  function refresh() { setGeneration(value => value + 1); onSaved(); }
  async function edit(fields: object) {
    await save('card', {
      project_id: item.project_id, id: item.id, expected_revision: item.revision, spec_id: item.spec_id,
      title: item.title, objective: item.objective, kind: item.kind, defect: item.defect ?? null, ...fields,
    });
    refresh();
  }

  return <>
    <EntityModal title={<EditableField value={item.title} disabled={!editable} placeholder="Card title" onSave={title => edit({ title })}
      renderView={value => <span>{value}</span>} />} onClose={onClose} onRefresh={refresh} variant="card"
      loading={query.loading} closeLabel="Close card dialog"
      badge={<><LifecycleActions item={item} onSaved={refresh} control="status" />
        {item.kind === 'bug' && <span className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-bold bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300 uppercase tracking-wide shrink-0"><Bug size={14} />Bug</span>}</>}
      headerAction={spec && <button onClick={() => setViewingSpec(true)} title="View linked spec"
        className="inline-flex min-w-0 items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300 hover:ring-2 hover:ring-violet-300 dark:hover:ring-violet-600 transition-all sm:max-w-[13rem]">
        <FileText size={11} className="shrink-0" /><span className="truncate">{spec.title}</span></button>}>
      <AccessibleTabList idBase={tabId} ariaLabel="Card sections" items={tabs} value={active} onValueChange={setActive} className="px-6 pt-3" />
      <div className="modal-body space-y-4">
        <ProgressMetrics key={item.revision} item={item} revisionKey={generation} />
        {query.error && <p className="text-red-600" role="alert">{query.error}</p>}
        <AccessibleTabPanel idBase={tabId} tabId={active} value={active}>
          {active === 'details' && <div className="space-y-4">
            <div>
              <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-1">Description</h4>
              <EditableField multiline value={item.objective ?? ''} placeholder="Add a description..." disabled={!editable}
                onSave={objective => edit({ objective })} renderView={value => <MarkdownContent content={value} />} />
            </div>
            {item.defect && ([{ key: 'observed', label: 'Observed behavior' }, { key: 'expected', label: 'Expected behavior' }, { key: 'reproduce', label: 'Steps to reproduce' }] as const).map(({ key, label }) =>
              <div key={key}><h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-1">{label}</h4>
                <EditableField multiline value={item.defect?.[key] ?? ''} disabled={!editable}
                  onSave={value => edit({ defect: { ...item.defect, [key]: value } })} renderView={value => <MarkdownContent content={value} />} />
              </div>)}
            {item.blocked_reason && <p className="text-sm text-red-700 dark:text-red-300">{item.blocked_reason}</p>}
          </div>}
          {active === 'progress' && <ProgressEditor key={item.revision} card={item} onSaved={refresh} />}
          {active === 'resources' && <ResourcePanel owner={item} />}
          {active === 'qa' && <Discussion subject={item} />}
          {active === 'references' && <ReferencesPanel subject={item} onSaved={refresh} />}
        </AccessibleTabPanel>
      </div>
    </EntityModal>
    {viewingSpec && spec && <StageEditor item={spec} kind="spec" boardId={item.project_id} singular="Spec" onClose={() => setViewingSpec(false)} onSaved={refresh} />}
  </>;
}
