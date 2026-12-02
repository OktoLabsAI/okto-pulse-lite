import { CircleAlert, CircleCheck, CircleHelp, CircleMinus, CircleX, LoaderCircle } from 'lucide-react';
import type { SpecValidationReportResult, SpecValidationWorkItem } from '@/types';

type ValidationReport = SpecValidationReportResult['validation_report'];
type OpenWorkItem = (item: SpecValidationWorkItem) => (() => void) | undefined;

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
  onRefresh?: () => void;
  onOpenItem?: OpenWorkItem;
}) {
  const report = result?.validation_report;
  const work = report?.remaining_work ?? [];
  const checks = report?.checks.filter(check => check.key !== 'requirement_lint' || check.mode === 'blocking') ?? [];
  const validated = Boolean(result && ['validated', 'in_progress', 'done'].includes(result.state));
  const cancelled = result?.state === 'cancelled';
  const requiredWork = report?.status === 'blocked' || report?.status === 'needs_input';
  const failedAssessment = !validated && checks.some(check =>
    check.key === 'qualitative_assessment' && check.native_result === 'failed');
  const passed = validated && report?.status === 'ready';
  const StatusIcon = loading ? LoaderCircle : passed ? CircleCheck : cancelled ? CircleMinus
    : failedAssessment ? CircleX : requiredWork ? CircleAlert : CircleHelp;
  const title = loading ? 'Checking pending work…'
    : cancelled ? 'Spec cancelled' : validated ? 'Spec validated'
    : failedAssessment ? 'Spec validation failed'
    : report?.status === 'ready' ? 'Ready to validate'
    : report?.status === 'needs_input' ? 'Validation needs evidence'
    : report?.status === 'blocked' ? 'Validation blocked' : 'Validation report unavailable';
  const resultMessage = report?.remaining_work_count
    ? `${report.remaining_work_count} pending validation item${report.remaining_work_count === 1 ? '' : 's'}`
    : passed ? 'The required validation checks are satisfied.'
    : report?.status === 'ready' && !cancelled ? 'The required checks are satisfied. Validation is ready to be recorded.'
    : null;

  return <section className="space-y-4 text-sm" aria-label="Validation report">
    <div className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 ${passed && !loading
      ? 'border-emerald-200 bg-emerald-50 dark:border-emerald-800 dark:bg-emerald-950/25'
      : failedAssessment && !loading ? 'border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950/25'
        : requiredWork && !loading
        ? 'border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/25'
        : 'border-surface-200 bg-surface-50 dark:border-surface-700 dark:bg-surface-900/40'}`}>
      <div className="flex items-start gap-3" role="status">
        <StatusIcon size={24} aria-hidden="true" className={`mt-0.5 shrink-0 ${loading ? 'animate-spin text-surface-500'
          : passed ? 'text-emerald-600 dark:text-emerald-400'
          : failedAssessment ? 'text-red-700 dark:text-red-400'
            : requiredWork ? 'text-amber-700 dark:text-amber-400' : 'text-surface-500'}`} />
        <div>
          <h3 className="text-base font-semibold text-surface-900 dark:text-white">{title}</h3>
          {!loading && failedAssessment && <p className="mt-1 text-sm text-surface-700 dark:text-surface-300">
            The assessment fell short of the Board’s score thresholds. See Spec Validation in Details.
          </p>}
          {!loading && resultMessage && <p className="mt-1 text-sm text-surface-700 dark:text-surface-300">{resultMessage}</p>}
        </div>
      </div>
      {onRefresh && <button type="button" className="btn btn-secondary text-xs" disabled={loading || submitting} onClick={onRefresh}>
        Check again
      </button>}
    </div>
    {report && <>
      {workGroups.map(([kind, title]) => {
        const items = work.filter(item => item.kind === kind && item.check !== 'knowledge_review');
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
      {report.knowledge_review && (report.knowledge_review.findings.length > 0 || report.knowledge_review.limited ||
        ['unavailable', 'restricted'].includes(report.knowledge_review.state)) && <section aria-label="Knowledge review" className="space-y-2">
        <h3 className="font-semibold">Knowledge review</h3>
        {report.knowledge_review.state === 'unavailable' && <p>The graph comparison is temporarily unavailable.</p>}
        {report.knowledge_review.state === 'restricted' && <p>Graph comparison requires access to the board knowledge.</p>}
        {report.knowledge_review.limited && <p>The comparison reached its decision limit.</p>}
        {report.knowledge_review.findings.map(item => {
          const task = work.find(row => row.id === item.id);
          const open = task && onOpenItem?.(task);
          return <article key={item.id} className="space-y-1 rounded-md border border-gray-200 p-3 dark:border-gray-700">
            <h4 className="font-semibold">{item.kind === 'contradiction' ? 'Contradiction' : 'Possible supersession'}</h4>
            <p><strong>Current decision</strong> · {item.decision_title}</p>
            <p className="whitespace-pre-wrap break-words text-xs">{item.decision_excerpt}</p>
            <p><strong>Prior decision</strong> · {item.prior.title}</p>
            <p className="whitespace-pre-wrap break-words text-xs">{item.prior.excerpt}</p>
            <code className="block break-all text-xs">{item.prior.source_ref}</code>
            {item.resolution
              ? <p className="break-words text-xs">{item.resolution.action === 'supersede' ? 'Supersedes prior decision' : 'Both decisions apply'} · {item.resolution.rationale}</p>
              : <p className="text-xs">Edit the current decision or record how it relates to the prior decision.</p>}
            {open && <button type="button" onClick={open} disabled={submitting} className="btn btn-secondary text-xs">Open current decision</button>}
          </article>;
        })}
      </section>}
      {checks.length > 0 && requiredWork && <details open={report.remaining_work === undefined} className="text-xs">
        <summary className="cursor-pointer font-semibold">All validation checks and policy</summary>
        <ul className="mt-2 divide-y divide-gray-200 dark:divide-gray-700">
          {checks.map(check => <li key={check.key} className="flex flex-wrap gap-x-2 gap-y-1 py-1.5">
            <span className="font-medium capitalize">{check.key.replace(/_/g, ' ')}</span>
            <span className={check.state === 'ready' ? 'text-gray-600 dark:text-gray-300' : 'text-amber-800 dark:text-amber-300'}>
              {checkLabel(check)}
            </span>
            {check.message && <span className="w-full text-gray-600 dark:text-gray-300">{check.message}</span>}
          </li>)}
        </ul>
      </details>}
    </>}
  </section>;
}

export function SpecRecordedFindings({ report, onOpenItem }: {
  report: ValidationReport;
  onOpenItem?: OpenWorkItem;
}) {
  const findings = report.review_findings ?? [];
  const reviewed = report.checks.some(check => check.key === 'spec_review' && check.native_result === 'review_recorded');
  if (findings.length === 0 && !reviewed) return null;

  return <section className="space-y-2 text-sm" aria-label="Recorded review">
    <h3 className="font-semibold">Recorded review</h3>
    {findings.length > 0 ? <ul className="space-y-2">
      {findings.map((finding, index) => {
        const open = finding.source_ref && onOpenItem?.({
          id: `review-${index}`, kind: 'repair', check: 'spec_review', action: 'resolve_finding',
          title: finding.detail, instruction: finding.remediation, source_ref: finding.source_ref,
          reason_codes: [], source_label: null, tool: null, fields: [], required_profiles: [],
        });
        return <li key={index} className="rounded-md border border-gray-200 p-3 dark:border-gray-700">
          <p className="text-xs font-semibold text-gray-700 dark:text-gray-200">
            {finding.severity === 'advisory' ? 'Advisory finding' : 'Blocking finding'}
          </p>
          <p className="mt-1">{finding.detail}</p>
          <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">{finding.remediation}</p>
          {open && <button type="button" onClick={open}
            className="mt-2 text-xs font-semibold text-violet-700 hover:underline dark:text-violet-300">Open affected item</button>}
        </li>;
      })}
    </ul> : <p className="text-xs text-gray-600 dark:text-gray-300">No findings were recorded.</p>}
  </section>;
}
