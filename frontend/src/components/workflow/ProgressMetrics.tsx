import { useState } from 'react';
import { call, type Item, useQuery } from '@/services/workspace';
import { PulseLoader } from '@/components/shared/PulseLoader';

interface Metric { percent: number | null; total: number | null }
interface Guide {
  implementation: Metric & { done: number | null };
  validation: Metric & { passed: number | null; failed: number | null; blocked: number | null; stale: number | null };
  pending: { code: string; summary: string; correction_ref: string | null }[];
  pending_count: number | null;
  page: { next_cursor: string | null };
}

export function ProgressMetrics({ item, revisionKey }: { item: Item; revisionKey: number }) {
  const [cursor, setCursor] = useState<string | null>(null);
  const query = useQuery(signal => call<Guide>('next', {
    project_id: item.project_id, target_type: item.entity_type, target_id: item.id, ...(cursor ? { cursor } : {}),
  }, signal), [item.id, revisionKey, cursor]);
  if (query.error) return <p className="text-sm text-red-600" role="alert">{query.error}</p>;
  if (!query.data) return <PulseLoader size="sm" label="Loading progress..." />;
  const { implementation, validation, pending, pending_count, page } = query.data;

  const metrics = [{ label: 'Implementation', metric: implementation, completed: implementation.done },
    { label: 'Validation', metric: validation, completed: validation.passed }];
  return <div className="space-y-3">
    <div className="grid gap-3 sm:grid-cols-2">
      {metrics.map(({ label, metric, completed }) => <div key={label} className="rounded-lg border border-surface-200 p-3 dark:border-surface-700">
        <div className="flex items-center justify-between gap-2 text-sm">
          <span className="font-medium">{label}</span>
          <span>{metric.percent === null ? 'Not defined' : `${metric.percent}% (${completed}/${metric.total})`}</span>
        </div>
        {metric.percent !== null && <progress className="mt-2 w-full accent-violet-600" max={100} value={metric.percent} aria-label={label} />}
        {label === 'Validation' && validation.total !== null && <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{validation.failed} failed · {validation.blocked} blocked · {validation.stale} stale</p>}
      </div>)}
    </div>
    <details open={Boolean(pending.length)}>
      <summary className="cursor-pointer text-sm font-medium">Pending items {pending_count !== null && `(${pending_count})`}</summary>
      <ul className="mt-2 space-y-1 text-xs text-gray-600 dark:text-gray-300">
        {pending.map((issue, index) => <li key={`${issue.code}-${index}`}>{issue.summary}
          {issue.correction_ref && <Correction refUri={issue.correction_ref} />}
        </li>)}
      </ul>
      <div className="mt-2 flex gap-2">
        {cursor && <button className="btn btn-secondary text-xs" onClick={() => setCursor(null)}>First page</button>}
        {page.next_cursor && <button className="btn btn-secondary text-xs" onClick={() => setCursor(page.next_cursor)}>More pending items</button>}
      </div>
    </details>
  </div>;
}

function Correction({ refUri }: { refUri: string }) {
  const query = useQuery(signal => call<{ entity: Item }>('read', { ref: refUri, section: 'summary' }, signal), [refUri]);
  return <span className="ml-2 font-medium text-violet-600 dark:text-violet-300" title={refUri}>
    Bug: {query.data?.entity.title ?? refUri.split('/').at(-1)}
  </span>;
}
