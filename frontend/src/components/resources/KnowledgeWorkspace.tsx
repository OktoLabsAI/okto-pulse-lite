import { useState, type FormEvent } from 'react';
import { BookOpen, ChevronDown, ChevronRight, Download, Plus, RefreshCw } from 'lucide-react';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { MarkdownContent } from '@/components/shared/MarkdownContent';
import { SearchInput } from '@/components/shared/SearchInput';
import { showErrorToast } from '@/lib/toastError';
import { call, details, labelState, save, useQuery, type Entity, type Item } from '@/services/workspace';

type SearchResult = { hits: { source: Item; layer: string; excerpt: string }[] };

export function KnowledgeWorkspace({ board, onClose }: { board: Item; onClose: () => void }) {
  return <EntityModal title="Knowledge Workspace" onClose={onClose} variant="workspace">
    <div className="modal-body"><ResourcePanel owner={board} searchable /></div>
  </EntityModal>;
}

function ResourcePreview({ item }: { item: Entity }) {
  const body = item.content ?? '';
  if (item.kind === 'mockup') {
    const csp = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; base-uri 'none'; navigate-to 'none'";
    const disableLinks = '<style>a,form{pointer-events:none}</style>';
    return <iframe title={item.title} className="h-80 w-full rounded-lg border border-gray-200 bg-white" sandbox="" referrerPolicy="no-referrer"
      srcDoc={`<!doctype html><meta http-equiv="Content-Security-Policy" content="${csp}">${disableLinks}${body}`} />;
  }
  const fence = '`'.repeat(Math.max(3, ...[...body.matchAll(/`+/g)].map(match => match[0].length + 1)));
  return <MarkdownContent content={item.kind === 'architecture_diagram' ? fence + 'mermaid\n' + body + '\n' + fence : body} className="text-xs" />;
}

function download(item: Entity) {
  const extension = item.kind === 'mockup' ? 'html' : item.kind === 'architecture_diagram' ? 'mmd' : 'md';
  const url = URL.createObjectURL(new Blob([item.content ?? ''], { type: 'application/octet-stream' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = (item.title.replace(/[^a-z0-9._-]/gi, '_') || 'resource') + '.' + extension;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ResourcePanel({ owner, searchable = false }: { owner: Item; searchable?: boolean }) {
  const [version, setVersion] = useState(0);
  const [expanded, setExpanded] = useState('');
  const [editing, setEditing] = useState<Entity | 'new'>();
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState('');
  const [layer, setLayer] = useState('both');
  const [search, setSearch] = useState<{ query: string; layer: string }>();
  const resources = useQuery(signal => details(owner.ref, 'resources', signal), [owner.ref, version]);
  const results = useQuery(signal => search ? call<SearchResult>('knowledge_search', { project_id: owner.project_id, ...search }, signal) : Promise.resolve(undefined),
    [owner.project_id, search, version]);
  const rows = (resources.data ?? []).filter(item => item.state === 'active' && item.owner_ref === owner.ref);
  const editable = !owner.archived && !['evaluate', 'done', 'cancelled'].includes(owner.state);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !editing) return;
    const fields = new FormData(event.currentTarget);
    const readField = (key: string) => String(fields.get(key) ?? '').trim();
    setBusy(true);
    try {
      const { entity } = await save('resource', { project_id: owner.project_id, owner_ref: owner.ref,
        kind: readField('kind'), title: readField('title'), content: readField('content'),
        ...(editing !== 'new' && { id: editing.id, expected_revision: editing.revision }),
      });
      setExpanded(entity.id);
      setEditing(undefined);
      setVersion(value => value + 1);
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  async function retire(item: Entity) {
    if (!window.confirm('Retire this resource? It will remain in history.')) return;
    try {
      await call('retire', { project_id: item.project_id, target_type: item.entity_type, target_id: item.id,
        expected_revision: item.revision, reason: 'Retired from the resource workspace' });
      setVersion(value => value + 1);
    } catch (error) {
      showErrorToast(error);
    }
  }

  return <div className="space-y-3">
    <div className="rounded-xl border border-gray-200 bg-gray-50/70 p-3 dark:border-gray-700 dark:bg-gray-900/40">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-gray-900 dark:text-white"><BookOpen size={15} className="text-amber-500" />Resources</h3>
        <div className="flex gap-2">
          <button type="button" onClick={() => setVersion(value => value + 1)}
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-gray-500 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-gray-800">
            <RefreshCw size={12} className={resources.loading ? 'animate-spin' : ''} />Refresh
          </button>
          {editable && <button type="button" onClick={() => setEditing('new')} className="btn btn-primary flex items-center gap-1 text-xs"><Plus size={14} />New Resource</button>}
        </div>
      </div>
      {searchable && <form className="mt-3 flex flex-wrap items-center gap-2" onSubmit={event => { event.preventDefault(); if (query.trim()) setSearch({ query: query.trim(), layer }); }}>
        <SearchInput value={query} onChange={setQuery} placeholder="Search knowledge…" />
        <select className="btn btn-secondary text-xs" aria-label="Knowledge layer" value={layer} onChange={event => setLayer(event.target.value)}>
          <option value="both">All layers</option><option value="working">Working</option><option value="canonical">Canonical</option>
        </select>
        <button type="submit" className="btn btn-secondary text-xs" disabled={!query.trim()}>Search</button>
        {search && <button className="btn btn-secondary text-xs" type="button" onClick={() => { setSearch(undefined); setQuery(''); }}>Clear search</button>}
      </form>}
    </div>
    {resources.error && <p className="text-red-600" role="alert">{resources.error}</p>}
    {search ? <section className="space-y-2">
      {results.error && <p className="text-red-600" role="alert">{results.error}</p>}
      {!results.loading && !results.data?.hits.length && <p className="text-sm text-gray-500">No matching knowledge</p>}
      {results.data?.hits.map((hit, index) => <article key={`${hit.source.ref}-${index}`} className="rounded-lg border border-gray-200 p-3 dark:border-gray-700">
        <h3 className="text-sm font-medium">{hit.source.title} <span className="text-xs text-indigo-600">{labelState(hit.layer)}</span></h3>
        <p className="text-xs text-gray-500">{hit.excerpt}</p>
      </article>)}
    </section> : <>
      {!resources.loading && !rows.length && <div className="rounded-lg border border-dashed border-gray-300 py-6 text-center dark:border-gray-700">
        <BookOpen size={28} className="mx-auto mb-2 text-gray-300 dark:text-gray-600" />
        <p className="text-sm text-gray-500 dark:text-gray-400">No resources yet</p>
      </div>}
      {rows.map(item => {
        const isExpanded = expanded === item.id;
        return <article key={item.id} className="overflow-hidden rounded-lg border border-gray-200 dark:border-gray-700">
          <div className="flex items-center gap-2 bg-white p-2.5 dark:bg-gray-900">
            <button type="button" aria-expanded={isExpanded} onClick={() => setExpanded(isExpanded ? '' : item.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
              <BookOpen size={14} className="shrink-0 text-amber-500" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-gray-900 dark:text-white">{item.title}</span>
                <span className="block truncate text-[10px] text-gray-400">{labelState(item.kind ?? '')} · v{item.content_revision}</span>
              </span>
              {isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            </button>
            <button type="button" title="Download" className="p-1 text-gray-400 hover:text-emerald-600" onClick={() => download(item)}><Download size={14} /></button>
            {editable && <><button className="btn btn-secondary text-xs" onClick={() => setEditing(item)}>Edit</button>
              <button className="btn btn-secondary text-xs" onClick={() => void retire(item)}>Retire</button></>}
          </div>
          {isExpanded && <div className="space-y-2 border-t border-gray-100 bg-gray-50/60 px-3 py-2 dark:border-gray-700 dark:bg-gray-950/40">
            <ResourcePreview item={item} />
          </div>}
        </article>;
      })}
    </>}
    {editing && <form key={editing === 'new' ? editing : editing.id} onSubmit={submit} className="space-y-3 rounded-lg border border-gray-200 p-4 dark:border-gray-700">
      <Field name="Kind"><select className={fieldClass} name="kind" defaultValue={editing === 'new' ? 'knowledge' : editing.kind}>
        <option value="knowledge">Knowledge</option><option value="mockup">Mockup</option><option value="architecture_diagram">Architecture diagram</option>
      </select></Field>
      <Field name="Title *"><input required className={fieldClass} name="title" defaultValue={editing === 'new' ? '' : editing.title} /></Field>
      <Field name="Content *"><textarea required rows={8} className={fieldClass} name="content" defaultValue={editing === 'new' ? '' : editing.content} /></Field>
      <div className="flex gap-2">
        <button type="button" className="btn btn-secondary" onClick={() => setEditing(undefined)}>Cancel</button>
        <button type="submit" className="btn btn-primary" disabled={busy}>Save resource</button>
      </div>
    </form>}
  </div>;
}
