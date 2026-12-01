import type { SpecValidationReportResult, SpecValidationWorkItem } from '@/types';

const workGroups = [
  ['repair', 'Fix in the Spec'],
  ['configuration', 'Board administrator'],
  ['decision', 'Reviewer decision'],
  ['access', 'Permissions needed'],
  ['unavailable', 'Could not verify'],
  ['evidence', 'Evidence for this validation'],
] as const;

function checkLabel(check: SpecValidationReportResult['validation_report']['checks'][number]) {
  if (check.reason_codes?.includes('disabled_by_spec_exception')) return 'Waived for this Spec';
  if (check.mode === 'off') return 'Disabled by policy';
  if (check.applicable === false || check.native_result === 'not_applicable') return 'Not applicable';
  if (check.mode === 'advisory') return 'Advisory';
  if (check.state === 'ready') return 'Passed';
  if (check.state === 'unavailable') return 'Could not verify';
  return check.native_result === 'failed' ? 'Failed' : 'Pending';
}

export function SpecValidationReport({
  result, loading, submitting, onRefresh, onOpenItem,
}: {
  result: SpecValidationReportResult | null;
  loading: boolean;
  submitting: boolean;
  onRefresh: () => void;
  onOpenItem?: (item: SpecValidationWorkItem) => (() => void) | undefined;
}) {
  const report = result?.validation_report;
  const work = report?.remaining_work ?? [];
  return <section className="space-y-4 rounded-lg border border-gray-200 p-4 text-sm dark:border-gray-700" aria-label="Validation report">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <p role="status" className="font-semibold text-gray-900 dark:text-white">
          {loading ? 'Checking pending work…' : result?.state === 'validated' && report?.status === 'ready'
            ? 'Spec validated' : report?.status === 'ready' ? 'All validation checks passed'
            : report?.status === 'needs_input' ? 'Validation needs evidence'
            : report?.status === 'blocked' ? 'Validation blocked' : 'Validation report unavailable'}
        </p>
        {!loading && report?.remaining_work_count != null && <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">
          {report.remaining_work_count === 0 ? 'No pending validation items under the current policy.'
            : `${report.remaining_work_count} pending validation item${report.remaining_work_count === 1 ? '' : 's'}`}
        </p>}
      </div>
      <button type="button" className="btn btn-secondary text-xs" disabled={loading || submitting} onClick={onRefresh}>
        Check again
      </button>
    </div>
    {report && <>
      {workGroups.map(([kind, title]) => {
        const items = work.filter(item => item.kind === kind);
        return items.length > 0 && <section key={kind} aria-label={title} className="space-y-2">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white">{title}</h3>
          <ul className="space-y-2">
            {items.map(item => {
              const open = onOpenItem?.(item);
              return <li key={item.id} className="rounded-md border border-gray-200 p-3 dark:border-gray-700">
                <p className="font-medium">{item.title}</p>
                {item.source_label && <p className="mt-0.5 break-words text-xs font-medium text-gray-700 dark:text-gray-200">{item.source_label}</p>}
                <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">{item.instruction}</p>
                {open && <button type="button" onClick={open} disabled={submitting}
                  className="mt-2 text-xs font-semibold text-violet-700 hover:underline dark:text-violet-300">Open affected item</button>}
                <details className="mt-2 text-xs text-gray-600 dark:text-gray-300">
                  <summary className="cursor-pointer">Reference and reason</summary>
                  <code className="mt-1 block break-all">{item.source_ref.type} · {item.source_ref.id}</code>
                  <code className="mt-1 block break-words">{item.reason_codes.join(', ')}</code>
                </details>
              </li>;
            })}
          </ul>
        </section>;
      })}
      {report.remaining_work_count != null && report.remaining_work_count > work.length && <p className="text-xs text-gray-600 dark:text-gray-300">
        Showing {work.length} items. Fix these and check again to see the remaining items.
      </p>}
      {report.review_findings?.some(finding => finding.severity === 'advisory') && <details className="text-xs">
        <summary className="cursor-pointer font-semibold">Review observations</summary>
        <ul className="mt-2 space-y-2">
          {report.review_findings.filter(finding => finding.severity === 'advisory').map((finding, index) => <li key={index}>
            <p>{finding.detail}</p>
            <p className="text-gray-600 dark:text-gray-300">{finding.remediation}</p>
          </li>)}
        </ul>
      </details>}
      {report.requirement_lint && <details className="text-xs">
        <summary className="cursor-pointer font-semibold">Requirement Lint · {report.requirement_lint.finding_count} advisory findings</summary>
        <ul className="mt-2 space-y-2">
          {report.requirement_lint.findings.map((finding, index) => <li key={`${finding.source_id}-${index}`}>
            <code className="break-all">{finding.source_id}</code>
            <p>{finding.message}</p>
            {finding.remediation && <p className="text-gray-600 dark:text-gray-300">{finding.remediation}</p>}
          </li>)}
        </ul>
      </details>}
      <details open={report.remaining_work === undefined} className="text-xs">
        <summary className="cursor-pointer font-semibold">All validation checks and policy</summary>
        <ul className="mt-2 divide-y divide-gray-200 dark:divide-gray-700">
          {report.checks.map(check => <li key={check.key} className="flex flex-wrap gap-x-2 gap-y-1 py-1.5">
            <span className="font-medium capitalize">{check.key.replace(/_/g, ' ')}</span>
            <span className={check.state === 'ready' ? 'text-gray-600 dark:text-gray-300' : 'text-amber-800 dark:text-amber-300'}>
              {checkLabel(check)}
            </span>
            {check.message && <span className="w-full text-gray-600 dark:text-gray-300">{check.message}</span>}
          </li>)}
        </ul>
      </details>
    </>}
  </section>;
}
