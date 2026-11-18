import { useState } from 'react';
import { FileText, GitBranch, Layers, Lightbulb, Microscope, Plus } from 'lucide-react';
import { SearchInput } from '@/components/shared/SearchInput';
import { ViewModeToggle } from '@/components/shared/ViewModeToggle';
import { PulseLoader } from '@/components/shared/PulseLoader';
import { AccessiblePaginator } from '@/components/shared/AccessiblePaginator';
import { HierarchicalList } from '@/components/shared/HierarchicalList';
import { useViewMode } from '@/hooks/useViewMode';
import { usePersistedPagination } from '@/hooks/usePersistedPagination';
import { details, labelState, projectRef, useQuery, type Entity } from '@/services/workspace';
import { StageEditor } from './StageEditor';
import { stateColors } from './LifecycleActions';
import type { StageProps } from '@/components/board/BoardStageContent';

export type StageKind = 'ideation' | 'refinement' | 'spec';
const configuration = {
  ideation: { heading: 'Ideations', singular: 'Ideation', plural: 'ideations', Icon: Lightbulb, empty: 'Ideations are the starting point of your development pipeline' },
  refinement: { heading: 'Refinements', singular: 'Refinement', plural: 'refinements', Icon: Microscope, empty: 'Refinements break down ideations into focused areas' },
  spec: { heading: 'Specifications', singular: 'Spec', plural: 'specs', Icon: FileText, empty: 'Specs define requirements before creating tasks' },
};
const specGroups = ['none', 'ideation', 'refinement', 'parents'];

export function StageList({ boardId, refreshKey, kind }: StageProps & { kind: StageKind }) {
  const { heading, singular, plural, Icon, empty } = configuration[kind];
  const [search, setSearch] = useState('');
  const [state, setState] = useState('');
  const groupingKey = `okto-pulse:specs:group-mode:${boardId}`;
  const [groupMode, setGroupMode] = useState(() => localStorage.getItem(groupingKey) || 'parents');
  const [showArchived, setShowArchived] = useState(false);
  const [noDerivation, setNoDerivation] = useState(false);
  const { viewMode, setViewMode } = useViewMode(plural);
  const { page, pageSize, setPagination } = usePersistedPagination(plural, boardId);
  const [selected, setSelected] = useState<Entity | 'new'>();
  const [generation, setGeneration] = useState(0);
  const query = useQuery(async signal => {
    const scope = projectRef(boardId);
    const [discoveries, specs] = await Promise.all([details(scope, 'discoveries', signal),
      kind === 'spec' || noDerivation ? details(scope, 'specs', signal) : Promise.resolve([])]);
    return { rows: kind === 'spec' ? specs : discoveries.filter(row => row.kind === kind), discoveries,
      derived: [...discoveries, ...specs].filter(row => !row.archived).map(row => row.source_id) };
  }, [boardId, refreshKey, generation, kind, noDerivation]);
  const collection = query.data?.rows ?? [];
  const states = kind === 'spec'
    ? ['draft', 'evaluate', 'in_progress', 'done', 'cancelled']
    : ['draft', 'evaluate', 'done', 'cancelled'];
  const matching = collection.filter(item => (showArchived || !item.archived) && (!state || item.state === state)
    && (!noDerivation || !query.data?.derived.includes(item.id))
    && [item.title, item.purpose, item.problem].some(text => text?.toLowerCase().includes(search.trim().toLowerCase())));
  const currentPage = Math.min(page, Math.max(1, Math.ceil(matching.length / pageSize)));
  const visible = matching.slice((currentPage - 1) * pageSize, currentPage * pageSize);
  const discovery = new Map(query.data?.discoveries.map(row => [row.id, row]));
  function getGroup(item: Entity) {
    const origin = discovery.get(item.source_id ?? '');
    if (!origin || kind === 'ideation' || kind === 'spec' && groupMode === 'none') return null;
    if (kind === 'refinement' || groupMode === 'parents') return origin.id;
    if (groupMode === 'refinement') return origin.kind === 'refinement' ? origin.id : null;
    return origin.kind === 'ideation' ? origin.id : origin.source_id ?? null;
  }
  const refresh = () => setGeneration(value => value + 1);
  const resetPage = () => setPagination(current => ({ ...current, page: 1 }));
  const pills = 'text-xs px-2.5 py-1 rounded-full transition-colors';

  return <div className="h-full flex flex-col">
    <div className="mb-4 flex shrink-0 flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">{heading}</h2>
        <span className="text-sm text-gray-400">({matching.length} of {collection.length})</span>
      </div>
      <div className="flex items-center gap-2">
        <SearchInput value={search} onChange={value => { setSearch(value); resetPage(); }} placeholder={`Search ${plural}…`} testId={`${plural}-search`} />
        <ViewModeToggle value={viewMode} onChange={setViewMode} testId={`${plural}-view-mode`} />
        {kind === 'spec' && <label className="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-white px-2 py-1 text-xs text-gray-600 dark:border-gray-700 dark:bg-surface-800 dark:text-gray-300">
          <Layers size={14} className="text-indigo-500" />
          <select aria-label="Group specs" className="w-28 bg-transparent text-xs font-medium outline-none dark:bg-surface-800" value={groupMode}
            onChange={event => { setGroupMode(event.target.value); localStorage.setItem(groupingKey, event.target.value); }}>
            {specGroups.map(value => <option value={value} key={value}>{labelState(value)}</option>)}
          </select>
        </label>}
        <button onClick={() => setSelected('new')} className="btn btn-primary flex items-center gap-1 text-sm"><Plus size={16} />New {singular}</button>
      </div>
    </div>
    <div className="mb-4 flex shrink-0 flex-wrap gap-1.5">
      {['', ...states].map(status => <button key={status} aria-pressed={state === status} onClick={() => { setState(status); resetPage(); }}
        className={`${pills} ${state === status ? 'bg-accent-500 text-white shadow-sm' : 'bg-gray-100 text-gray-600 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-300 dark:hover:bg-gray-600'}`}>
        {status ? labelState(status) : 'All'}
      </button>)}
      {kind !== 'spec' && <button aria-pressed={noDerivation} onClick={() => { setNoDerivation(value => !value); resetPage(); }}
        className={`inline-flex items-center gap-1 ml-2 ${pills} ${noDerivation ? 'bg-cyan-600 text-white shadow-sm' : 'bg-gray-100 text-gray-500 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-400'}`}>
        <GitBranch size={12} />No derivation
      </button>}
      <button onClick={() => { setShowArchived(value => !value); resetPage(); }} className={`${pills} ${kind === 'spec' ? 'ml-2' : ''} ${showArchived ? 'bg-amber-500 text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-400'}`}>
        {showArchived ? 'Hide archived' : 'Show archived'}
      </button>
    </div>
    <div className="min-h-0 flex-1 overflow-y-auto" data-testid={`${plural}-${viewMode}`}>
      {query.error ? <div role="alert" className="py-12 text-center text-sm text-red-600">{query.error}</div> : query.loading && !query.data
        ? <PulseLoader size="sm" label={`Loading ${plural}...`} />
        : matching.length === 0 ? <div className="text-center py-12">
          <Icon size={40} className="mx-auto text-gray-300 dark:text-gray-600 mb-3" />
          <p className="text-gray-500 dark:text-gray-400 mb-2">{search ? `No results for “${search}”` : state ? `No ${plural} with this status` : `No ${plural} yet`}</p>
          <p className="text-sm text-gray-400 dark:text-gray-500 mb-4">{empty}</p>
          {!search && !state && <button onClick={() => setSelected('new')} className="btn btn-primary text-sm">Create your first {singular.toLowerCase()}</button>}
        </div> : <HierarchicalList items={visible} viewMode={viewMode} groupingEnabled={kind === 'refinement' || kind === 'spec' && groupMode !== 'none'}
          ungroupedMode="flat" getItemKey={item => item.id} getGroupKey={getGroup} getGroupTitle={key => discovery.get(key)?.title ?? ''}
          groupIcon={Layers} renderItem={item => <button onClick={() => setSelected(item)}
              className={`group w-full text-left bg-white dark:bg-surface-800/80 border border-surface-200/80 dark:border-surface-700/40 rounded-xl p-4 cursor-pointer hover:border-accent-300 dark:hover:border-accent-600/40 hover:shadow-card-hover dark:hover:shadow-card-dark-hover transition-all duration-200 ${item.archived ? 'opacity-50' : ''}`}>
              <div className="mb-1 flex items-center gap-2">
                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${stateColors[item.state] ?? stateColors.draft}`}>{labelState(item.state)}</span>
                <span className="text-xs text-gray-400">v{item.revision}</span>
              </div>
              <h3 className="font-medium text-gray-900 dark:text-white text-sm truncate">{item.title}</h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 line-clamp-2">{item.purpose ?? item.problem}</p>
            </button>} />}
    </div>
    <AccessiblePaginator page={currentPage} pageSize={pageSize} totalFiltered={matching.length} totalOverall={collection.length}
      itemCount={visible.length} loading={query.loading} error={query.error} onRetry={refresh} onPaginationChange={setPagination}
      ariaLabel={`${heading} pagination`} emptyMessage={`No ${heading.toLowerCase()} match the active filters.`} />
    {selected && <StageEditor kind={kind} item={selected === 'new' ? undefined : selected} boardId={boardId} singular={singular}
      onClose={() => setSelected(undefined)} onSaved={refresh} />}
  </div>;
}
