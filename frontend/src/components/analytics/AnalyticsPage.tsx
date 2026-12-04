import { useState, useEffect, useCallback } from 'react';
import { Download } from 'lucide-react';
import { Breadcrumb } from './Breadcrumb';
import { DateFilter } from './DateFilter';
import { OverviewDashboard } from './OverviewDashboard';
import { BoardDashboard } from './BoardDashboard';
import { EntityDetail } from './EntityDetail';
import { BugClustersView } from './BugClustersView';
import { useDashboardApi } from '@/services/api';

type AnalyticsLevel =
  | 'overview'
  | 'board'
  | 'entity'
  | 'bug-clusters';

interface AnalyticsState {
  level: AnalyticsLevel;
  boardId?: string;
  boardName?: string;
  entityType?: 'ideation' | 'spec' | 'refinement' | 'card';
  entityId?: string;
  entityName?: string;
}

function daysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().split('T')[0];
}

function today(): string {
  return new Date().toISOString().split('T')[0];
}

function decodePathSegment(segment: string): string | undefined {
  try {
    return decodeURIComponent(segment);
  } catch {
    return undefined;
  }
}

// Deriva state inicial do pathname atual. O overlay já só monta AnalyticsPage
// quando showAnalytics=true, então aqui só precisamos decidir entre overview e
// drill. Dedicated Board analytics surfaces are real URLs so refresh,
// browser history and copied links preserve the selected evidence scope.
function stateFromPath(pathname: string): AnalyticsState {
  const entityMatch = pathname.match(/^\/analytics\/boards\/([^/]+)\/entities\/(ideation|spec|refinement|card)\/([^/]+)\/?$/);
  if (entityMatch) {
    const boardId = decodePathSegment(entityMatch[1]);
    const entityId = decodePathSegment(entityMatch[3]);
    if (boardId !== undefined && entityId !== undefined) {
      return {
        level: 'entity',
        boardId,
        boardName: '',
        entityType: entityMatch[2] as AnalyticsState['entityType'],
        entityId,
        entityName: '',
      };
    }
  }
  const clustersMatch = pathname.match(/^\/analytics\/boards\/([^/]+)\/bug-clusters\/?$/);
  if (clustersMatch) {
    const boardId = decodePathSegment(clustersMatch[1]);
    if (boardId !== undefined) return { level: 'bug-clusters', boardId, boardName: '' };
  }
  const boardMatch = pathname.match(/^\/analytics\/boards\/([^/]+)/);
  if (boardMatch) {
    const boardId = decodePathSegment(boardMatch[1]);
    if (boardId !== undefined) return { level: 'board', boardId, boardName: '' };
  }
  return { level: 'overview' };
}

function pathFromState(state: AnalyticsState): string {
  if (state.level === 'bug-clusters' && state.boardId) return `/analytics/boards/${encodeURIComponent(state.boardId)}/bug-clusters`;
  if (state.level === 'overview') return '/analytics';
  if (state.level === 'board' && state.boardId) {
    return `/analytics/boards/${encodeURIComponent(state.boardId)}`;
  }
  if (state.level === 'entity' && state.boardId && state.entityType && state.entityId) {
    return `/analytics/boards/${encodeURIComponent(state.boardId)}/entities/${state.entityType}/${encodeURIComponent(state.entityId)}`;
  }
  if (state.boardId) return `/analytics/boards/${encodeURIComponent(state.boardId)}`;
  return '/analytics';
}

function dateFromSearch(name: 'from' | 'to', fallback: string): string {
  const value = new URLSearchParams(window.location.search).get(name);
  return value && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : fallback;
}

const retiredBoardRoute = /^\/analytics\/boards\/[^/]+\/(?:canonical-coverage(?:\/specs\/[^/]+)?|delivery-intelligence|flow-health(?:\/settings)?|kg-effectiveness)\/?$/;

function dateSearchParams(from: string, to: string): URLSearchParams {
  return new URLSearchParams({ from, to });
}

export function AnalyticsPage() {
  const api = useDashboardApi();
  const [state, setState] = useState<AnalyticsState>(() =>
    stateFromPath(window.location.pathname),
  );
  const [from, setFrom] = useState(() => dateFromSearch('from', daysAgo(30)));
  const [to, setTo] = useState(() => dateFromSearch('to', today()));
  const [exporting, setExporting] = useState(false);

  // Sincroniza state com popstate (back/forward do browser).
  useEffect(() => {
    const handlePopstate = () => {
      const nextFrom = dateFromSearch('from', daysAgo(30));
      const nextTo = dateFromSearch('to', today());
      const { pathname, search, hash } = window.location;
      const next = stateFromPath(pathname);
      if (next.level === 'board' && retiredBoardRoute.test(pathname)) {
        const query = new URLSearchParams(search);
        for (const key of [...query.keys()]) {
          if (key !== 'from' && key !== 'to') query.delete(key);
        }
        const dates = query.toString();
        window.history.replaceState(window.history.state, '', `${pathFromState(next)}${dates ? `?${dates}` : ''}${hash}`);
      }
      setState(next);
      setFrom(nextFrom);
      setTo(nextTo);
    };
    handlePopstate();
    window.addEventListener('popstate', handlePopstate);
    return () => window.removeEventListener('popstate', handlePopstate);
  }, []);

  // Resolve o board name quando entramos via URL (deep-link) sem nome ainda.
  useEffect(() => {
    if (state.level !== 'overview' && state.boardId && !state.boardName) {
      api.getBoard(state.boardId).then(
        (b: { name: string }) => {
          setState((prev) =>
            prev.boardId === state.boardId && !prev.boardName
              ? { ...prev, boardName: b.name }
              : prev,
          );
        },
        () => {
          /* ignore — breadcrumb cai no fallback 'Board' */
        },
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.boardId, state.level]);

  // Empurra nova URL quando o state muda por navegação interna (clique em board/entity).
  const pushPath = useCallback((next: AnalyticsState, nextFrom = from, nextTo = to) => {
    const nextUrl = `${pathFromState(next)}?${dateSearchParams(nextFrom, nextTo)}`;
    if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
      window.history.pushState({}, '', nextUrl);
    }
  }, [from, to]);

  const handleDateChange = (newFrom: string, newTo: string) => {
    setFrom(newFrom);
    setTo(newTo);
    pushPath(state, newFrom, newTo);
  };

  const navigateToOverview = () => {
    const next: AnalyticsState = { level: 'overview' };
    setState(next);
    pushPath(next);
  };

  const navigateToBoard = (boardId: string, boardName: string) => {
    const next: AnalyticsState = { level: 'board', boardId, boardName };
    setState(next);
    pushPath(next);
  };

  const navigateToEntity = (
    entityType: 'ideation' | 'spec' | 'refinement' | 'card',
    entityId: string,
    entityName: string,
  ) => {
    const next: AnalyticsState = {
      boardId: state.boardId,
      boardName: state.boardName,
      level: 'entity',
      entityType,
      entityId,
      entityName,
    };
    setState(next);
    pushPath(next);
  };


  const buildBreadcrumbSegments = () => {
    const rootLabel = state.level === 'overview' ? 'Analytics (Global)' : 'Analytics';
    const segments = [{ label: rootLabel, onClick: navigateToOverview }];

    if (state.level !== 'overview') {
      segments.push({
        label: state.boardName || 'Board',
        onClick: () =>
          navigateToBoard(state.boardId!, state.boardName!),
      });
    }

    if (state.level === 'bug-clusters') {
      segments.push({ label: 'Bug clusters', onClick: undefined as unknown as () => void });
    }
    if (state.level === 'entity') {
      segments.push({
        label: state.entityName || 'Entity',
        onClick: undefined as unknown as () => void,
      });
    }

    return segments;
  };

  const handleExportCsv = async () => {
    if (exporting) return;
    setExporting(true);
    try {
      if (state.level === 'overview') {
        await api.exportOverviewCsv(from, to);
      } else if (state.level === 'board' && state.boardId) {
        await api.exportBoardCsv(state.boardId, from, to);
      } else if (state.level === 'entity' && state.boardId && state.entityType && state.entityId) {
        await api.exportEntityCsv(state.boardId, state.entityType, state.entityId);
      }
    } catch (err) {
      console.error('Export CSV failed:', err);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4 px-8 py-6 max-w-[1920px] mx-auto">
      {/* Header row: Breadcrumb + DateFilter + Export */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <Breadcrumb segments={buildBreadcrumbSegments()} />

        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">
          {state.level !== 'bug-clusters' && <DateFilter from={from} to={to} onChange={handleDateChange} />}
          {state.level === 'board' && <button className="border rounded px-3 py-1.5 text-sm" type="button" onClick={() => {
            const next: AnalyticsState = { ...state, level: 'bug-clusters' };
            setState(next);
            window.history.pushState({}, '', pathFromState(next));
          }}>Bug clusters</button>}
          {(state.level === 'overview' || state.level === 'board' || state.level === 'entity') && <button
            onClick={handleExportCsv}
            disabled={exporting}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md
              bg-gray-200 dark:bg-gray-700 text-gray-700 dark:text-gray-300
              hover:bg-gray-300 dark:hover:bg-gray-600 transition-colors
              disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Download className={`w-3.5 h-3.5 ${exporting ? 'animate-pulse' : ''}`} />
            {exporting ? 'Exporting...' : 'Export CSV'}
          </button>}
        </div>
      </div>

      {/* Content based on level */}
      {state.level === 'bug-clusters' && state.boardId && <BugClustersView key={state.boardId}
        boardId={state.boardId} onBack={() => navigateToBoard(state.boardId!, state.boardName ?? '')} />}
      {state.level === 'overview' && (
        <OverviewDashboard from={from} to={to} onSelectBoard={navigateToBoard} />
      )}
      {state.level === 'board' && state.boardId && (
        <BoardDashboard
          boardId={state.boardId}
          from={from}
          to={to}
          onSelectEntity={navigateToEntity}
        />
      )}
      {state.level === 'entity' && state.boardId && state.entityId && state.entityType && (
        <EntityDetail
          boardId={state.boardId}
          entityType={state.entityType}
          entityId={state.entityId}
          from={from}
          to={to}
        />
      )}
    </div>
  );
}
