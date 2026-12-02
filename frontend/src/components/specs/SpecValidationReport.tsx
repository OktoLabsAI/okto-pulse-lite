import type { SpecValidationReportResult, SpecValidationWorkItem } from '@/types';
import { RecordedQualitativeAssessment } from './SpecQualitativeAssessment';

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
  result, loading, submitting, onRefresh, onOpenItem, showLint = true,
}: {
  result: SpecValidationReportResult | null;
  loading: boolean;
  submitting: boolean;
  onRefresh?: () => void;
  showLint?: boolean;
  onOpenItem?: OpenWorkItem;
}) {
  const report = result?.validation_report;
  const work = report?.remaining_work ?? [];
  return <section className="space-y-4 rounded-lg border border-gray-200 p-4 text-sm dark:border-gray-700" aria-label="Validation report">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <p role="status" className="font-semibold text-gray-900 dark:text-white">
          {loading ? 'Checking pending work…' : result?.state === 'validated' && report?.status === 'ready'
            ? 'Spec validated' : report?.status === 'ready' ? 'Ready to validate'
            : report?.status === 'needs_input' ? 'Validation needs evidence'
            : report?.status === 'blocked' ? 'Validation blocked' : 'Validation report unavailable'}
        </p>
        {!loading && report?.remaining_work_count != null && <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">
          {report.remaining_work_count === 0 ? 'No pending validation items under the current policy.'
            : `${report.remaining_work_count} pending validation item${report.remaining_work_count === 1 ? '' : 's'}`}
        </p>}
      </div>
      {onRefresh && <button type="button" className="btn btn-secondary text-xs" disabled={loading || submitting} onClick={onRefresh}>
        Check again
      </button>}
    </div>
    {report && <>
      {report.qualitative_review && <RecordedQualitativeAssessment review={report.qualitative_review} />}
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
      <SpecRecordedFindings report={report} onOpenItem={onOpenItem} submitting={submitting} />
      {showLint && report.requirement_lint && <details className="text-xs">
        <summary className="cursor-pointer font-semibold">Requirement Lint · {report.requirement_lint.finding_count} advisory findings</summary>
        <SpecLintFindings lint={report.requirement_lint} />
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

export function SpecRecordedFindings({ report, onOpenItem, submitting = false, includeBlocking = false }: {
  report: ValidationReport;
  onOpenItem?: OpenWorkItem;
  submitting?: boolean;
  includeBlocking?: boolean;
}) {
  const findings = (report.review_findings ?? []).filter(finding => includeBlocking || finding.severity === 'advisory');
  const reviewed = report.checks.some(check => check.key === 'spec_review' && check.native_result === 'review_recorded');
  if (findings.length === 0 && (!reviewed || report.review_findings?.length)) return null;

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
          {open && <button type="button" onClick={open} disabled={submitting}
            className="mt-2 text-xs font-semibold text-violet-700 hover:underline dark:text-violet-300">Open affected item</button>}
        </li>;
      })}
    </ul> : <p className="text-xs text-gray-600 dark:text-gray-300">No findings were recorded.</p>}
  </section>;
}

export function SpecLintFindings({ lint }: {
  lint: NonNullable<SpecValidationReportResult['validation_report']['requirement_lint']>;
}) {
  return <div className="space-y-2 text-xs">
    <p>{lint.evaluated_rule_count} checks run · {lint.finding_count} advisory {lint.finding_count === 1 ? 'finding' : 'findings'}</p>
    {lint.findings.length > 0 ? <ul className="space-y-2">
      {lint.findings.map((finding, index) => <li key={finding.source_id + ':' + index} className="rounded border border-gray-200 p-2 dark:border-gray-700">
        <p>{finding.message}</p>
        {finding.remediation && <p className="text-gray-600 dark:text-gray-300">{finding.remediation}</p>}
        <code className="break-all text-gray-500 dark:text-gray-400">{finding.source_id}</code>
      </li>)}
    </ul> : <p>No advisory findings.</p>}
    {lint.finding_count > lint.findings.length && <p>Showing {lint.findings.length} of {lint.finding_count} findings.</p>}
  </div>;
}
