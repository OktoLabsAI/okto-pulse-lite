import { useEffect, useId, useState } from 'react';
import { READINESS_CHANGED } from '@/lib/readinessEvents';
import { useDashboardApi } from '@/services/api';
import type { ScopeProgress, ScopeProgressItem, ScopeProgressMetric } from '@/types/scope-progress';

const statusLabels: Record<ScopeProgressItem['status'], string> = {
  done: 'Done',
  pending: 'Pending',
  blocked: 'Blocked',
  unassigned: 'Unassigned',
  ambiguous: 'Multiple owners',
  passed: 'Passed',
  failed: 'Failed',
  not_run: 'Not run',
  stale: 'Stale',
};

const kindLabels = {
  criterion: 'Criterion',
  scenario: 'Scenario',
  scope: 'Scope',
};

function ProgressMetric({ label, unit, value }: { label: string; unit: string; value: ScopeProgressMetric }) {
  const counts = `${value.completed} of ${value.total} ${unit}`;
  return <div className="min-w-0">
    <p className="font-medium">{label}</p>
    {value.percent !== 'unknown' && <progress
      aria-label={label} aria-valuetext={`${value.percent}%, ${counts}`}
      max={100} value={value.percent}
      className="mt-1 h-2 w-full accent-blue-600"
    />}
    <p className="text-xs text-gray-600 dark:text-gray-400">
      {value.percent === 'unknown' ? 'Unknown' : `${value.percent}%`} · {counts}
    </p>
  </div>;
}

export function ScopeProgressPanel({ boardId, specId, cardId, revision, active = true }: {
  boardId: string; specId: string; cardId?: string; revision?: number | string; active?: boolean;
}) {
  const api = useDashboardApi();
  const heading = useId();
  const [refresh, setRefresh] = useState(0);
  const scope = JSON.stringify([boardId, specId, cardId, revision, refresh]);
  const [page, setPage] = useState<{ scope: string; cursor: string; snapshot: string }>();
  const requestedPage = page?.scope === scope ? page : undefined;
  const key = JSON.stringify([scope, requestedPage?.cursor]);
  const [result, setResult] = useState<{ key: string; value?: ScopeProgress; failed?: true }>();
  const current = result?.key === key ? result : undefined;
  const value = current?.value;

  useEffect(() => {
    const onChange = () => setRefresh(current => current + 1);
    if (active) window.addEventListener(READINESS_CHANGED, onChange);
    return () => window.removeEventListener(READINESS_CHANGED, onChange);
  }, [active]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    void Promise.resolve().then(() => api.getScopeProgress(boardId, specId, {
      cardId, cursor: requestedPage?.cursor,
    }, controller.signal)).then(response => {
      if (response.board_id !== boardId || response.spec_id !== specId || response.card_id !== (cardId ?? null)
        || (requestedPage && response.snapshot_id !== requestedPage.snapshot)) throw new Error('Progress scope changed');
      if (!controller.signal.aborted) setResult({ key, value: response });
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ key, failed: true });
    });
    return () => controller.abort();
  }, [active, api, boardId, cardId, key, requestedPage, specId]);

  if (!active) return null;
  return <section aria-labelledby={heading} className="space-y-3 rounded-xl border border-gray-200 p-4 text-sm dark:border-gray-700">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h4 id={heading} className="font-semibold">Recorded progress</h4>
      <button type="button" className="btn btn-secondary text-xs" onClick={() => setRefresh(current => current + 1)}>
        Refresh progress
      </button>
    </div>
    {current?.failed ? <p role="status">Progress unavailable. Refresh to check the current scope.</p>
      : value ? <>
        <p className="text-xs text-gray-600 dark:text-gray-400">
          Spec revision {value.spec_revision}{cardId && ` · Card revision ${value.revision}`}
          {' · '}{value.lifecycle.replace(/_/g, ' ')}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <ProgressMetric label="Implementation" unit="criteria completed" value={value.implementation} />
          <ProgressMetric label="Validation" unit="scenarios passed" value={value.validation} />
        </div>
        {value.blocking_count > 0 && <p className="text-amber-700 dark:text-amber-400">
          Blocking items {value.blocking_count}
        </p>}
        {value.items.length > 0 && <details open={requestedPage ? true : undefined}>
          <summary className="cursor-pointer text-sm font-medium">Criteria and scenarios</summary>
          <ul className="mt-2 divide-y divide-gray-200 dark:divide-gray-700">
            {value.items.map(item => <li key={`${item.kind}:${item.id}`} className="break-words py-2">
              <p className="font-medium">{item.label}</p>
              <p className="text-xs text-gray-600 dark:text-gray-400">
                {kindLabels[item.kind]} · {statusLabels[item.status]}{item.blocking && ' · Blocks completion'}
              </p>
              {item.reason && <p className="text-xs">{item.reason}</p>}
            </li>)}
          </ul>
          <div className="mt-2 flex flex-wrap gap-2">
            {requestedPage && <button type="button" className="btn btn-secondary text-xs" onClick={() => setPage(undefined)}>
              First items
            </button>}
            {value.next_cursor && <button type="button" className="btn btn-secondary text-xs"
              onClick={() => setPage({ scope, cursor: value.next_cursor!, snapshot: value.snapshot_id })}>
              Next items
            </button>}
          </div>
        </details>}
      </> : <p role="status">Loading progress…</p>}
  </section>;
}
