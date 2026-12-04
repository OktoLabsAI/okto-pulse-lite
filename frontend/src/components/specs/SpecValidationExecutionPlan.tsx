import type { SpecValidationReportResult, SpecValidationWorkItem } from '@/types';

type ValidationReport = SpecValidationReportResult['validation_report'];

interface Props {
  report: ValidationReport;
  anchorTexts?: Record<string, string>;
  taskTitles?: Record<string, string>;
  onOpenItem?: (item: SpecValidationWorkItem) => (() => void) | undefined;
}

export function SpecValidationExecutionPlan({ report, anchorTexts, taskTitles, onOpenItem }: Props) {
  const check = report.checks.find(item => item.key === 'execution_plan');
  const pending = (report.remaining_work ?? []).filter(item => item.check === 'execution_plan');
  const scope = report.review_scope;
  const tasks = new Map<string, { obligations: string[]; scenarios: string[] }>();

  if (scope) {
    for (const { source_ref: source, task_ids } of scope.obligations) {
      for (const id of task_ids) {
        const task = tasks.get(id) ?? { obligations: [], scenarios: [] };
        task.obligations.push(source.id);
        tasks.set(id, task);
      }
    }
    for (const { id: scenario, task_ids } of scope.scenarios) {
      for (const id of task_ids) {
        const task = tasks.get(id) ?? { obligations: [], scenarios: [] };
        task.scenarios.push(scenario);
        tasks.set(id, task);
      }
    }
  }

  return <section aria-label="Execution plan" className="space-y-3 rounded-lg border border-surface-200 p-3 text-sm dark:border-surface-700">
    <h4 className="font-semibold">Execution plan</h4>
    <p className="text-xs">{check?.message ?? 'Execution plan status could not be verified.'}</p>
    {pending.length > 0 && <ul className="space-y-2 text-xs">
      {pending.map(item => {
        const open = onOpenItem?.(item);
        return <li key={item.id}>
          <p className="font-semibold">{item.source_label ?? item.title}</p>
          <p>{item.instruction}</p>
          {open && <button type="button" onClick={open}
            className="font-semibold text-violet-700 hover:underline dark:text-violet-300">Open affected item</button>}
        </li>;
      })}
    </ul>}
    {scope && <>
      <dl className="flex flex-wrap gap-x-5 gap-y-2 text-xs">
        {[['Linked Tasks', tasks.size], ['Obligations', scope.obligations.length], ['Test scenarios', scope.scenarios.length]].map(([label, count]) =>
          <div key={label} className="flex gap-1.5">
            <dt>{label}</dt><dd className="font-semibold tabular-nums">{count}</dd>
          </div>)}
      </dl>
      {scope.truncated && <p className="text-xs">This is a partial view. Open Coverage for the full breakdown.</p>}
      {[...tasks.entries()].sort(([a], [b]) => (taskTitles?.[a] ?? a).localeCompare(taskTitles?.[b] ?? b))
        .map(([id, { obligations, scenarios }]) => <details key={id} className="rounded-md border border-surface-200 p-2 text-xs dark:border-surface-700">
          <summary className="cursor-pointer break-words font-semibold">{taskTitles?.[id] ?? id}</summary>
          {([['Obligations', obligations], ['Test scenarios', scenarios]] as const)
            .filter(([, ids]) => ids.length > 0)
            .map(([label, ids]) => <div key={label} className="mt-2 space-y-1">
              <p className="font-semibold">{label}</p>
              <ul className="list-disc space-y-1 break-words pl-4">
                {ids.map(sourceId => <li key={sourceId}>{anchorTexts?.[sourceId] ?? sourceId}</li>)}
              </ul>
            </div>)}
        </details>)}
    </>}
  </section>;
}
