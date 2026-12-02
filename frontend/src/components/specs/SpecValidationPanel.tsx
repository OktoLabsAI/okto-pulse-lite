import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import {
  FileCheck2,
  RefreshCw,
} from 'lucide-react';

import { QualityPanel } from '@/components/quality';
import {
  AccessibleTabList,
  AccessibleTabPanel,
} from '@/components/shared/AccessibleTabs';
import {
  PreviousResultsSection,
  TechnicalAuditSection,
  ValidationCycleHeader,
  ValidationCycleStatusBadge,
  type ValidationCycleState,
} from '@/components/validation-cycle/ValidationCyclePrimitives';
import { useDashboardApi } from '@/services/api';
import type {
  SpecStatus,
  SpecValidationCycleSummary,
  SpecValidationReportResult,
  SpecValidationWorkItem,
  ValidationCycleCheckSummary,
  ValidationTechnicalAudit,
} from '@/types';

import { SpecChecklistPanel } from './SpecChecklistPanel';
import { SpecPlanningSummary, SpecValidationSummaryCard } from './SpecPlanningSummary';
import { ContextualHelpLink } from '@/components/help/ContextualHelpLink';
import { SpecDecompositionPanel } from './SpecDecompositionPanel';
import { RecordedQualitativeAssessment } from './SpecQualitativeAssessment';
import { SpecValidationExecutionPlan } from './SpecValidationExecutionPlan';
import { SpecValidationHistoryPanel } from './SpecValidationHistoryPanel';
import { SpecLintFindings, SpecRecordedFindings, SpecValidationReport } from './SpecValidationReport';
import { canSubmitFromSpecStatus } from './specValidationAvailability';

type ValidationSubTab =
  | 'spec-validation'
  | 'decomposition'
  | 'checklist'
  | 'requirement-lint';

interface SpecValidationPanelProps {
  unified?: boolean;
  boardId: string;
  specId: string;
  specVersion: number;
  specEdition: number;
  specStatus: SpecStatus;
  canReadChecklist: boolean;
  canExecuteChecklist: boolean;
  canReadValidation: boolean;
  canReadQuality: boolean;
  /** Spec item labels by stable child id. */
  anchorTexts?: Record<string, string>;
  taskTitles?: Record<string, string>;
  specArchived: boolean;
  validationHistoryRefreshKey?: number;
  onAssessmentRecorded?: () => void;
  onOpenRequirementLintHelp?: () => void;
  onSubmitValidation?: () => void;
  canSubmitValidation?: boolean;
  canReadDecomposition?: boolean;
  canSubmitDecomposition?: boolean;
  onReviewPlanningComponent?: (key: string) => void;
  onCheckPending?: () => void;
  onOpenWorkItem?: (item: SpecValidationWorkItem) => (() => void) | undefined;
}

interface CurrentValidationCardProps {
  edition: number;
  state: ValidationCycleState;
  headline: string;
  description: string;
  children: ReactNode;
}

function CurrentValidationCard({
  edition,
  state,
  headline,
  description,
  children,
}: CurrentValidationCardProps) {
  return (
    <section
      className={`overflow-hidden rounded-xl border ${
        state === 'passed'
          ? 'border-emerald-200 bg-emerald-50/60 dark:border-emerald-800 dark:bg-emerald-950/20'
          : state === 'failed'
            ? 'border-red-200 bg-red-50/60 dark:border-red-800 dark:bg-red-950/20'
            : state === 'in_progress'
              ? 'border-violet-200 bg-violet-50/60 dark:border-violet-800 dark:bg-violet-950/20'
              : 'border-surface-200 bg-white dark:border-surface-700 dark:bg-surface-900/30'
      }`}
      data-testid="spec-validation-current"
    >
      <header className="flex w-full items-start justify-between gap-3 p-4 text-left">
        <span>
          <span className="block text-[11px] font-semibold uppercase tracking-wide text-surface-500 dark:text-surface-400">
            Current validation
          </span>
          <span className="mt-1 block text-sm font-semibold text-surface-900 dark:text-white">
            {headline}
          </span>
          <span className="mt-2 block text-xs text-surface-500 dark:text-surface-400">
            {description}
          </span>
        </span>
        <span className="flex shrink-0 items-center">
          <ValidationCycleStatusBadge state={state} />
        </span>
      </header>
      <div
        className="border-t border-surface-200 p-4 dark:border-surface-700"
        data-edition={edition}
      >
        {children}
      </div>
    </section>
  );
}

function normalizedValidationState(status: string | undefined): ValidationCycleState | null {
  switch (status?.trim().toLowerCase()) {
    case 'not_started':
    case 'missing':
      return 'not_started';
    case 'pending':
    case 'running':
    case 'in_progress':
      return 'in_progress';
    case 'success':
    case 'pass':
    case 'passed':
    case 'approved':
      return 'passed';
    case 'failed':
    case 'fail':
    case 'rejected':
      return 'failed';
    case 'blocked':
    case 'warning':
    case 'needs_attention':
      return 'needs_attention';
    case 'completed':
    case 'recorded':
    case 'current':
      return 'completed';
    default:
      return null;
  }
}

function specValidationState(
  status: SpecStatus,
  currentResultStatus: string | null,
  cycleState: SpecValidationCycleSummary['cycle_state'] | null,
  loading: boolean,
): ValidationCycleState {
  if (currentResultStatus) {
    return normalizedValidationState(currentResultStatus) ?? 'completed';
  }
  if (loading) return status === 'draft' ? 'not_started' : 'in_progress';
  if (cycleState === 'in_progress' || cycleState === 'pending') return 'in_progress';
  if (status === 'draft') return 'not_started';
  if (canSubmitFromSpecStatus(status)) return 'in_progress';
  // Without an explicit current result, post-validation lifecycle states are
  // inconclusive. Only a persisted failed outcome is presented as Failed.
  return 'needs_attention';
}

function checkValidationState(
  check: ValidationCycleCheckSummary | undefined,
  loading: boolean,
): ValidationCycleState {
  if (loading) return 'in_progress';
  if (!check) return 'not_started';
  if (check.status.trim().toLowerCase() === 'off') return 'completed';
  const state = normalizedValidationState(check.status);
  if (state !== 'completed') return state ?? 'needs_attention';
  return normalizedValidationState(check.summary) ?? 'completed';
}

function humanizeAction(value: string): string {
  const normalized = value.split('_').join(' ').trim();
  return normalized
    ? `${normalized.charAt(0).toUpperCase()}${normalized.slice(1)}`
    : value;
}

export function SpecValidationPanel({
  unified = false,
  boardId,
  specId,
  specVersion,
  specEdition,
  specStatus,
  canReadChecklist,
  canExecuteChecklist,
  canReadValidation,
  canReadQuality,
  anchorTexts,
  taskTitles,
  specArchived,
  validationHistoryRefreshKey = 0,
  onAssessmentRecorded,
  onOpenRequirementLintHelp,
  onSubmitValidation,
  canSubmitValidation = false,
  canReadDecomposition = false,
  canSubmitDecomposition = false,
  onReviewPlanningComponent,
  onCheckPending,
  onOpenWorkItem,
}: SpecValidationPanelProps) {
  const api = useDashboardApi();
  const apiRef = useRef(api);
  apiRef.current = api;
  const tabIdPrefix = useId();
  const tabs = useMemo(() => [
    ...(canReadValidation
      ? [{ id: 'spec-validation' as const, label: 'Spec Validation' }]
      : []),
    ...(canReadDecomposition ? [{ id: 'decomposition' as const, label: 'Task decomposition' }] : []),
    ...(canReadChecklist
      ? [{ id: 'checklist' as const, label: 'Checklist' }]
      : []),
    ...(canReadQuality
      ? [{ id: 'requirement-lint' as const, label: 'Requirement lint' }]
      : []),
  ], [
    canReadDecomposition,
    canReadChecklist,
    canReadQuality,
    canReadValidation,
  ]);
  const [activeTab, setActiveTab] = useState<ValidationSubTab>(
    () => tabs[0]?.id ?? 'spec-validation',
  );
  const [previousExpanded, setPreviousExpanded] = useState(false);
  const [detailsExpanded, setDetailsExpanded] = useState(false);
  const [detailsVisited, setDetailsVisited] = useState(false);
  const detailsRef = useRef<HTMLDivElement>(null);
  const focusReviewRef = useRef(false);
  useEffect(() => {
    setDetailsExpanded(false);
    setDetailsVisited(false);
  }, [specId, specEdition]);
  useEffect(() => {
    if (detailsExpanded && focusReviewRef.current) {
      detailsRef.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')?.focus();
      focusReviewRef.current = false;
    }
  }, [detailsExpanded, activeTab]);
  const [technicalAuditExpanded, setTechnicalAuditExpanded] = useState(false);
  const [cycleSummary, setCycleSummary] =
    useState<SpecValidationCycleSummary | null>(null);
  const [cycleLoading, setCycleLoading] = useState(true);
  const [cycleError, setCycleError] = useState<string | null>(null);
  const [cycleReloadKey, setCycleReloadKey] = useState(0);
  const [reportResult, setReportResult] = useState<SpecValidationReportResult | null>(null);
  const [reportLoading, setReportLoading] = useState(unified);
  const [reportError, setReportError] = useState<string | null>(null);
  const [technicalAudit, setTechnicalAudit] =
    useState<ValidationTechnicalAudit | null>(null);
  const [technicalAuditLoading, setTechnicalAuditLoading] = useState(false);
  const [technicalAuditError, setTechnicalAuditError] = useState<string | null>(null);
  const technicalAuditLoadKeyRef = useRef<string | null>(null);


  useEffect(() => {
    if (unified || !(
      canReadChecklist
      || canReadDecomposition
      || canReadValidation
      || canReadQuality
    )) {
      setCycleSummary(null);
      setCycleLoading(false);
      setCycleError(null);
      return undefined;
    }
    const controller = new AbortController();
    setCycleLoading(true);
    setCycleError(null);
    apiRef.current.getValidationCycle('spec', specId, {
      includePrevious: false,
      includePlanning: true,
      signal: controller.signal,
    })
      .then((summary) => {
        if (controller.signal.aborted) return;
        if (
          summary.subject_type !== 'spec'
          || summary.subject_id !== specId
          || summary.edition !== specEdition
        ) {
          throw new Error('The validation-cycle summary does not match this Spec edition.');
        }
        setCycleSummary(summary);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setCycleSummary(null);
          setCycleError(
            error instanceof Error
              ? error.message
              : 'Validation-cycle summary could not be loaded.',
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCycleLoading(false);
      });
    return () => controller.abort();
  }, [
    canReadDecomposition,
    canReadChecklist,
    canReadQuality,
    canReadValidation,
    cycleReloadKey,
    specEdition,
    specId,
    unified,
    validationHistoryRefreshKey,
  ]);

  useEffect(() => {
    if (!unified) return;
    const controller = new AbortController();
    setReportLoading(true);
    setReportError(null);
    apiRef.current.runSpecValidation(specId, { request_id: crypto.randomUUID() }, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return;
        const report = result.validation_report;
        if (report.edition !== specEdition || report.spec_revision < specVersion
            || (report.planning_manifest && report.planning_manifest.spec_id !== specId)) {
          throw new Error('The report does not match this Spec revision. Refresh the Spec and try again.');
        }
        setReportResult(result);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setReportResult(null);
        setReportError(error instanceof Error ? error.message : 'The validation report could not be loaded.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setReportLoading(false);
      });
    return () => controller.abort();
  }, [unified, specId, specEdition, specVersion, cycleReloadKey, validationHistoryRefreshKey]);

  const report = !reportLoading && !reportError ? reportResult?.validation_report : undefined;
  const reportChecklist = report?.checks.find(check => check.key === 'curated_checklist');
  const checklistRecorded = Boolean(reportChecklist?.result_ids?.length);
  const reportLint = report?.checks.find(check => check.key === 'requirement_lint');

  const checksByType = useMemo(() => new Map(
    (cycleSummary?.checks ?? []).map((check) => [check.result_type, check]),
  ), [cycleSummary]);
  const lintCheck = checksByType.get('requirement_lint');
  const checklistCheck = checksByType.get('curated_checklist');
  const lintState = checkValidationState(lintCheck, cycleLoading);
  const checklistState = checkValidationState(checklistCheck, cycleLoading);
  const checklistNotRequired = checklistCheck?.status.trim().toLowerCase() === 'off';

  useEffect(() => {
    if (!tabs.some((tab) => tab.id === activeTab) && tabs[0]) {
      setActiveTab(tabs[0].id);
    }
  }, [activeTab, tabs]);

  const currentResult = cycleSummary?.current_result?.subject_edition === specEdition
    && cycleSummary.current_result.result_type === 'spec_validation'
    ? cycleSummary.current_result
    : null;
  const validationState = specValidationState(
    specStatus,
    currentResult?.status ?? null,
    cycleSummary?.cycle_state ?? null,
    cycleLoading,
  );
  const [workspaceReloadKey, setWorkspaceReloadKey] = useState(0);
  // Hidden sections retain their last read revision; reopening consumes the latest.
  const sectionRevisions = useRef<Partial<Record<ValidationSubTab, number>>>({});
  sectionRevisions.current[activeTab] = validationHistoryRefreshKey + workspaceReloadKey;
  const refreshCycle = () => setCycleReloadKey((value) => value + 1);
  const refreshWorkspace = () => {
    refreshCycle();
    setWorkspaceReloadKey(value => value + 1);
  };
  const summary = cycleSummary?.subject_id === specId && cycleSummary.edition === specEdition
    ? cycleSummary.validation_summary : undefined;
  const canConclude = summary?.next_action === 'submit_spec_validation' && canSubmitValidation && !!onSubmitValidation;
  const pendingComponent = summary?.next_action
    ? cycleSummary?.planning_readiness?.components.find(item => item.next_action === summary.next_action)
    : undefined;
  const sectionByComponent: Record<string, ValidationSubTab> = {
    spec_validation: 'spec-validation', decomposition: 'decomposition', curated_checklist: 'checklist',
    requirement_lint: 'requirement-lint',
  };
  const pendingSection = pendingComponent && sectionByComponent[pendingComponent.key];
  const canReviewPending = pendingSection
    ? tabs.some(tab => tab.id === pendingSection) : !!pendingComponent && !!onReviewPlanningComponent;
  const reviewPending = () => {
    if (pendingSection) {
      focusReviewRef.current = true;
      setActiveTab(pendingSection);
      setDetailsVisited(true);
      setDetailsExpanded(true);
    } else if (pendingComponent) onReviewPlanningComponent?.(pendingComponent.key);
  };
  const currentHeadline = validationState === 'not_started'
    ? `No result for Edition ${specEdition}`
    : cycleLoading
      ? 'Loading current validation…'
      : validationState === 'in_progress'
        ? `Edition ${specEdition} is ready for validation`
        : validationState === 'passed'
          ? `Edition ${specEdition} validation is complete`
          : validationState === 'completed'
            ? `Edition ${specEdition} validation is recorded`
            : `Edition ${specEdition} needs attention`;
  const currentDescription = validationState === 'not_started'
    ? 'The validation workspace creates a new current result when this Spec enters its validation stage.'
    : currentResult
      ? 'The current validation result for this edition is shown below.'
      : 'Review the checks below for the current edition.';

  useEffect(() => {
    if (!canReadValidation || !technicalAuditExpanded || !currentResult) {
      return undefined;
    }
    const loadKey = [
      specId,
      specEdition,
      currentResult.result_type,
      currentResult.result_id,
    ].join(':');
    if (technicalAuditLoadKeyRef.current === loadKey) return undefined;
    const controller = new AbortController();
    setTechnicalAuditLoading(true);
    setTechnicalAuditError(null);
    apiRef.current.getValidationTechnicalAudit(
      'spec',
      specId,
      currentResult.result_id,
      'spec_validation',
      controller.signal,
    ).then((audit) => {
      if (controller.signal.aborted) return;
      if (
        audit.result_id !== currentResult.result_id
        || audit.subject_type !== 'spec'
        || audit.subject_id !== specId
        || audit.result_type !== 'spec_validation'
        || audit.subject_edition !== specEdition
      ) {
        throw new Error('The technical audit does not match this Spec edition.');
      }
      technicalAuditLoadKeyRef.current = loadKey;
      setTechnicalAudit(audit);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setTechnicalAudit(null);
        setTechnicalAuditError(
          error instanceof Error ? error.message : 'Technical audit could not be loaded.',
        );
      }
    }).finally(() => {
      if (!controller.signal.aborted) setTechnicalAuditLoading(false);
    });
    return () => controller.abort();
  }, [
    canReadValidation,
    currentResult,
    specEdition,
    specId,
    technicalAuditExpanded,
  ]);

  return (
    <div className="space-y-4 p-4" data-testid="spec-validation-workspace">
      <ValidationCycleHeader
        title="Validation"
        edition={specEdition}
        description={unified ? 'Check what is pending under the Board’s current validation settings.' : 'One planning conclusion, with independent assessments, criteria and histories for this edition.'}
        icon={<FileCheck2 size={18} className="text-violet-600 dark:text-violet-300" aria-hidden="true" />}
        actions={(
          <span className="flex flex-wrap items-center gap-2">
            {onCheckPending && <button type="button" className="btn btn-primary text-sm" onClick={onCheckPending}>
              Check pending work
            </button>}
            <button
              type="button"
              onClick={refreshWorkspace}
              disabled={unified ? reportLoading : cycleLoading}
              aria-label="Refresh validation cycle"
              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-surface-300 bg-white px-3 py-2 text-xs font-semibold text-surface-700 hover:bg-surface-50 disabled:opacity-50 dark:border-surface-600 dark:bg-surface-800 dark:text-surface-200"
            >
              <RefreshCw size={14} className={(unified ? reportLoading : cycleLoading) ? 'animate-spin' : ''} aria-hidden="true" />
              Refresh
            </button>
          </span>
        )}
      />

      {unified && reportError && <p role="alert" className="text-sm text-red-700 dark:text-red-300">
        {reportError}
      </p>}
      {!unified && cycleError && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/30 dark:text-red-300"
        >
          Validation-cycle state could not be verified. {cycleError}
        </p>
      )}

      {unified ? <SpecValidationReport
        result={report ? reportResult : null} loading={reportLoading} submitting={false}
        onOpenItem={onOpenWorkItem} showLint={false}
      /> : <SpecValidationSummaryCard summary={summary} edition={specEdition} loading={cycleLoading}
        actionLabel={canConclude ? 'Conclude planning validation' : 'Review pending check'}
        onAction={canConclude ? onSubmitValidation : canReviewPending ? reviewPending : undefined}
      />}

      <button type="button" aria-expanded={detailsExpanded} aria-controls={`${tabIdPrefix}-details`}
        className="btn btn-secondary text-sm" onClick={() => {
          setDetailsVisited(true);
          setDetailsExpanded(value => !value);
        }}>Details</button>
      <ContextualHelpLink sectionId="spec-validation" className="ml-3 text-sm">How validation works</ContextualHelpLink>
      <div id={`${tabIdPrefix}-details`} ref={detailsRef} hidden={!detailsExpanded} className="space-y-4">
      {detailsVisited && <>
      {!unified && !summary && canSubmitValidation && onSubmitValidation && <button type="button" onClick={onSubmitValidation}
        className="btn btn-primary text-sm">Conclude planning validation</button>}
      {!unified && <SpecPlanningSummary readiness={cycleSummary?.planning_readiness} loading={cycleLoading}
        onReview={{
          ...(canReadValidation ? { spec_validation: () => setActiveTab('spec-validation') } : {}),
          ...(canReadDecomposition ? { decomposition: () => setActiveTab('decomposition') } : {}),
          ...(canReadChecklist ? { curated_checklist: () => setActiveTab('checklist') } : {}),
          ...(canReadQuality ? { requirement_lint: () => setActiveTab('requirement-lint') } : {}),
          ...Object.fromEntries(onReviewPlanningComponent ? [
            'acceptance_coverage', 'test_card_coverage', 'business_coverage', 'technical_coverage',
            'contract_coverage', 'integration_coverage', 'observability_coverage', 'task_requirement_links',
            'decision_verification', 'code_evidence', 'architecture', 'resource_coverage',
          ].map(key => [key, () => onReviewPlanningComponent(key)]) : []),
        }} />}

      <AccessibleTabList
        idBase={tabIdPrefix}
        ariaLabel="Spec validation sections"
        items={tabs}
        value={activeTab}
        onValueChange={setActiveTab}
        variant="secondary"
      />

      {canReadValidation && (
        <AccessibleTabPanel
          idBase={tabIdPrefix}
          tabId="spec-validation"
          value={activeTab}
          mount="lazy-keep"
          className="space-y-4"
        >
          {unified ? <section data-testid="spec-validation-current" className="space-y-4 rounded-lg border border-surface-200 p-3 dark:border-surface-700">
            {reportLoading ? <p role="status" className="text-xs">Loading the qualitative assessment…</p> :
              report?.qualitative_review?.dimensions ? <RecordedQualitativeAssessment review={report.qualitative_review} /> :
              <p className="text-xs">{report
                ? 'No qualitative assessment has been submitted for this Spec edition.'
                : 'The qualitative assessment could not be verified.'}</p>}
            {report && <SpecRecordedFindings report={report} onOpenItem={onOpenWorkItem} includeBlocking />}
          </section> : <>
          <CurrentValidationCard
            edition={specEdition}
            state={validationState}
            headline={currentHeadline}
            description={currentDescription}
          >
            <SpecValidationHistoryPanel
              key={`current:${workspaceReloadKey}`}
              specId={specId}
              currentEdition={specEdition}
              refreshKey={validationHistoryRefreshKey}
              view="current"
              anchorTexts={anchorTexts}
            />
          </CurrentValidationCard>

          {(cycleSummary?.remaining_actions.length ?? 0) > 0 && (
            <section
              className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 dark:border-amber-800 dark:bg-amber-950/25"
              aria-labelledby="spec-validation-remaining-actions-title"
            >
              <h4 id="spec-validation-remaining-actions-title" className="text-xs font-semibold text-amber-900 dark:text-amber-100">
                Remaining actions
              </h4>
              <ul className="mt-2 list-inside list-disc space-y-1 text-xs text-amber-800 dark:text-amber-200">
                {cycleSummary!.remaining_actions.map((action) => (
                  <li key={action}>{humanizeAction(action)}</li>
                ))}
              </ul>
            </section>
          )}

          <PreviousResultsSection
            expanded={previousExpanded}
            onToggle={() => setPreviousExpanded((value) => !value)}
            count={cycleSummary?.previous_result_count}
            title="Previous validations"
            description="Earlier validation attempts and completed editions."
            testId="spec-validation-previous"
          >
            <SpecValidationHistoryPanel
              key={`previous:${workspaceReloadKey}`}
              specId={specId}
              currentEdition={specEdition}
              refreshKey={validationHistoryRefreshKey}
              view="previous"
              anchorTexts={anchorTexts}
            />
          </PreviousResultsSection>

          <TechnicalAuditSection
            expanded={technicalAuditExpanded}
            onToggle={() => setTechnicalAuditExpanded((value) => !value)}
            testId="spec-validation-technical-audit"
          >
            {technicalAuditLoading ? (
              <p role="status" className="text-xs text-surface-500 dark:text-surface-400">
                Loading technical audit…
              </p>
            ) : technicalAuditError ? (
              <p role="alert" className="text-xs text-red-700 dark:text-red-300">
                Technical audit could not be loaded. {technicalAuditError}
              </p>
            ) : technicalAudit && currentResult
              && technicalAudit.result_id === currentResult.result_id ? (
              <dl className="grid gap-2 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-surface-500 dark:text-surface-400">Result identifier</dt>
                  <dd className="mt-0.5 break-all font-mono text-surface-800 dark:text-surface-100">{technicalAudit.result_id}</dd>
                </div>
                <div>
                  <dt className="text-surface-500 dark:text-surface-400">Processing fence</dt>
                  <dd className="mt-0.5 font-mono text-surface-800 dark:text-surface-100">
                    subject r{technicalAudit.technical_audit.subject_version} · head r{technicalAudit.technical_audit.head_revision}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-surface-500 dark:text-surface-400">Immutable record</dt>
                  <dd className="mt-0.5 break-all font-mono text-surface-800 dark:text-surface-100">{technicalAudit.technical_audit.receipt_id}</dd>
                </div>
              </dl>
            ) : (
              <p className="text-xs text-surface-500 dark:text-surface-400">
                No technical record exists for the current edition.
              </p>
            )}
          </TechnicalAuditSection>
          </>}
        </AccessibleTabPanel>
      )}

      {canReadDecomposition && <AccessibleTabPanel idBase={tabIdPrefix} tabId="decomposition" value={activeTab} mount="lazy-keep" className="space-y-3">
        {unified ? (
          reportLoading ? <p role="status" className="text-xs">Loading the execution plan…</p> :
            report ? <SpecValidationExecutionPlan report={report} anchorTexts={anchorTexts}
              taskTitles={taskTitles} onOpenItem={onOpenWorkItem} /> :
            <p className="text-xs">Execution plan status could not be verified.</p>
        ) : <SpecDecompositionPanel specId={specId} edition={specEdition}
          canSubmit={canSubmitDecomposition && (canSubmitFromSpecStatus(specStatus) || specStatus === 'validated') && !specArchived}
          refreshKey={validationHistoryRefreshKey + workspaceReloadKey + cycleReloadKey}
          onRecorded={() => { refreshCycle(); onAssessmentRecorded?.(); }} />}
      </AccessibleTabPanel>}

      {canReadChecklist && (
        <AccessibleTabPanel idBase={tabIdPrefix} tabId="checklist" value={activeTab} mount="lazy-keep" className="space-y-3">
          {unified ? <div data-testid="spec-validation-checklist-summary" className="rounded-lg border border-surface-200 p-3 text-xs dark:border-surface-700">
            {reportLoading ? <p role="status">Loading checklist status…</p> :
              reportChecklist?.state === 'unavailable' || !reportChecklist ? <p>{reportChecklist?.message ?? 'Checklist status could not be verified.'}</p> :
              reportChecklist.mode === 'off' ? <p>Checklist is not required for this Spec edition.</p> :
              reportChecklist.state === 'blocked' ? <div className="space-y-1">
                <p>{reportChecklist.native_result === 'checklist_item_failed'
                  ? 'A required checklist item failed.'
                  : 'This Board requires a checklist for validation. No result is recorded for this edition.'}</p>
                {onCheckPending && Boolean(report?.checklist_items.length) && <p>Use Check pending work to record the checklist result.</p>}
              </div> :
              reportChecklist.mode === 'advisory' ? <p>{checklistRecorded
                ? 'An advisory checklist result is recorded for this edition.'
                : 'The Board makes this checklist optional. No checklist was submitted for this edition.'}</p> :
              <p>The required checklist is complete.</p>}
          </div> : <div className="flex items-center justify-between gap-3 rounded-lg border border-surface-200 bg-surface-50 px-3 py-2 dark:border-surface-700 dark:bg-surface-900/40" data-testid="spec-validation-checklist-summary">
            <p className="text-xs text-surface-600 dark:text-surface-300">
              {checklistNotRequired ? 'Checklist is disabled for this board.' : checklistCheck?.summary || 'Required checklist result for the current edition.'}
            </p>
            <ValidationCycleStatusBadge state={checklistState} label={checklistNotRequired ? 'Not required' : undefined} />
          </div>}
          {(!unified || (checklistRecorded && reportChecklist?.mode !== 'off' && reportChecklist?.state !== 'unavailable')) && <SpecChecklistPanel
            refreshKey={validationHistoryRefreshKey + workspaceReloadKey}
            active={detailsExpanded && activeTab === 'checklist'}
            boardId={boardId}
            specId={specId}
            expectedSpecVersion={specVersion}
            expectedSpecEdition={specEdition}
            canRead={canReadChecklist}
            canExecute={!unified && canExecuteChecklist}
            validationStageActive={canSubmitFromSpecStatus(specStatus)}
            showHistory={!unified}
            embedded
            onStateChange={unified ? undefined : refreshCycle}
          />}
        </AccessibleTabPanel>
      )}

      {canReadQuality && (
        <AccessibleTabPanel idBase={tabIdPrefix} tabId="requirement-lint" value={activeTab} mount="lazy-keep" className="space-y-3">
          {unified ? <div data-testid="spec-validation-lint-summary" className="space-y-2">
            {reportLoading ? <p role="status" className="text-xs">Loading requirement lint…</p> :
              report?.requirement_lint ? <>
                <p className="text-xs font-semibold">Requirement lint completed automatically</p>
                {reportLint?.message && <p className="text-xs">{reportLint.message}</p>}
                <SpecLintFindings lint={report.requirement_lint} />
              </> :
              <p className="text-xs">{reportLint?.message ?? 'Requirement lint could not be verified.'}</p>}
          </div> : <>
          <div className="flex items-center justify-between gap-3 rounded-lg border border-surface-200 bg-surface-50 px-3 py-2 dark:border-surface-700 dark:bg-surface-900/40" data-testid="spec-validation-lint-summary">
            <p className="text-xs text-surface-600 dark:text-surface-300">{lintCheck?.summary || 'Advisory observations for requirements in this edition.'}</p>
            <ValidationCycleStatusBadge state={lintState} />
          </div>
          <QualityPanel
            refreshKey={sectionRevisions.current['requirement-lint'] ?? 0}
            subjectType="spec"
            subjectId={specId}
            subjectVersion={specVersion}
            subjectEdition={specEdition}
            subjectStatus={specStatus}
            subjectArchived={specArchived}
            canRead={canReadQuality}
            canAssess={false}
            canProposeQuestions={false}
            anchorTexts={anchorTexts}
            embedded
            onAssessmentRecorded={() => {
              refreshCycle();
              onAssessmentRecorded?.();
            }}
            onOpenHelp={onOpenRequirementLintHelp}
          />
          </>}
        </AccessibleTabPanel>
      )}

      </>}
      </div>
    </div>
  );
}
