import { useEffect, useId, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  Check,
  Plus,
  RefreshCw,
  Shield,
  Trash2,
  X,
} from 'lucide-react';
import toast from 'react-hot-toast';

import { useDialogFocusTrap } from '@/hooks/useDialogFocusTrap';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';
import { useDashboardApi } from '@/services/api';
import { AuthenticatedFetchError } from '@/lib/authFetch';
import type {
  BoardSettings,
  ChecklistSpecState,
  QualityFindingAnchorType,
  SpecValidationMetric,
  SpecValidationPinpointInput,
  SpecValidationSubmitResponse,
  SpecValidationAssessmentInput,
  SpecValidationChecklistInput,
  SpecValidationReportResult,
  SpecReviewFinding,
  SpecValidationWorkItem,
  SpecPlanningManifest,
  SpecQualitativeAssessment,
  SpecDecompositionInput,
  ValidationSubmissionFence,
} from '@/types';
import { ValidationErrorDisplay } from './ValidationErrorDisplay';
import { decompositionReady, emptyDecomposition, SpecDecompositionFields } from './SpecDecompositionFields';
import { SpecValidationReport } from './SpecValidationReport';
import { QualitativeAssessmentFields, qualitativeDimensions, type QualitativeDraft } from './SpecQualitativeAssessment';

interface SubmitSpecValidationModalProps {
  specId: string;
  specTitle: string;
  boardId: string;
  specVersion: number;
  specEdition?: number;
  settings: BoardSettings;
  canReadChecklist: boolean;
  canExecuteChecklist: boolean;
  canSubmitDecomposition?: boolean;
  unified?: boolean;
  refreshKey?: number;
  restoreFocusFallback?: (opener: HTMLElement | null) => HTMLElement | null;
  onClose: () => void;
  onSubmitted?: (result: SpecValidationSubmitResponse) => void;
  onValidationChanged?: () => void;
  onOpenWorkItem?: (item: SpecValidationWorkItem) => (() => void) | undefined;
}

const MIN_JUSTIFICATION_LENGTH = 10;

const METRIC_DEFINITIONS: Array<{
  metric: SpecValidationMetric;
  label: string;
  description: string;
  direction: 'min' | 'max';
  thresholdKey:
    | 'min_spec_confidence'
    | 'min_spec_clarity'
    | 'min_spec_assertiveness'
    | 'min_spec_decidability'
    | 'max_spec_ambiguity';
  fallback: number;
}> = [
  {
    metric: 'confidence',
    label: 'Confidence',
    description: "The evaluator's confidence in this assessment.",
    direction: 'min',
    thresholdKey: 'min_spec_confidence',
    fallback: 70,
  },
  {
    metric: 'clarity',
    label: 'Clarity',
    description: 'How clearly the Spec defines the problem, solution and requirements.',
    direction: 'min',
    thresholdKey: 'min_spec_clarity',
    fallback: 80,
  },
  {
    metric: 'assertiveness',
    label: 'Assertiveness',
    description: 'How direct, measurable and testable the statements are.',
    direction: 'min',
    thresholdKey: 'min_spec_assertiveness',
    fallback: 80,
  },
  {
    metric: 'decidability',
    label: 'Decidability',
    description: 'How well the Spec provides concrete parameters for implementation decisions.',
    direction: 'min',
    thresholdKey: 'min_spec_decidability',
    fallback: 80,
  },
  {
    metric: 'ambiguity',
    label: 'Ambiguity',
    description: 'How much room remains for conflicting interpretations. Lower is better.',
    direction: 'max',
    thresholdKey: 'max_spec_ambiguity',
    fallback: 30,
  },
];

const ANCHOR_OPTIONS: Array<{ value: QualityFindingAnchorType; label: string }> = [
  { value: 'whole_artifact', label: 'Whole Spec' },
  { value: 'field', label: 'Field' },
  { value: 'structured_child', label: 'Structured item' },
  { value: 'qa', label: 'Q&A item' },
];

interface MetricDraft {
  score: number;
  justification: string;
}

interface PinpointDraft extends SpecValidationPinpointInput {
  key: string;
}

function newPinpoint(): PinpointDraft {
  return {
    key: `pinpoint-${crypto.randomUUID()}`,
    metrics: ['clarity'],
    kind: 'problem',
    severity: 'medium',
    excerpt: '',
    recommendation: '',
    rationale: '',
    anchor_type: 'whole_artifact',
    anchor_ref: null,
    detail: '',
  };
}

export function SubmitSpecValidationModal({
  specId,
  specTitle,
  boardId,
  specVersion,
  specEdition,
  settings,
  canReadChecklist,
  canExecuteChecklist,
  canSubmitDecomposition = false,
  unified = false,
  refreshKey = 0,
  restoreFocusFallback,
  onClose,
  onSubmitted,
  onValidationChanged,
  onOpenWorkItem,
}: SubmitSpecValidationModalProps) {
  const currentSpecEdition = specEdition ?? 1;
  const api = useDashboardApi();
  const thresholds = useMemo(() => Object.fromEntries(
    METRIC_DEFINITIONS.map((definition) => [
      definition.metric,
      settings[definition.thresholdKey] ?? definition.fallback,
    ]),
  ) as Record<SpecValidationMetric, number>, [settings]);
  const [metrics, setMetrics] = useState<Record<SpecValidationMetric, MetricDraft>>(
    () => Object.fromEntries(METRIC_DEFINITIONS.map((definition) => [
      definition.metric,
      { score: settings[definition.thresholdKey] ?? definition.fallback, justification: '' },
    ])) as Record<SpecValidationMetric, MetricDraft>,
  );
  const [pinpoints, setPinpoints] = useState<PinpointDraft[]>([]);
  const [recommendation, setRecommendation] = useState<'approve' | 'reject' | null>(null);
  const [includeDecomposition, setIncludeDecomposition] = useState(false);
  const [decomposition, setDecomposition] = useState<SpecDecompositionInput>(emptyDecomposition);
  const [submitting, setSubmitting] = useState(false);
  const submissionAttempt = useRef<{ body: string; key: string } | null>(null);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const [checklistState, setChecklistState] =
    useState<ChecklistSpecState | null>(null);
  const [submissionFence, setSubmissionFence] =
    useState<ValidationSubmissionFence | null>(null);
  const planningManifest = useRef<SpecPlanningManifest | null>(null);
  const draftDirty = useRef(false);
  draftDirty.current = includeDecomposition || pinpoints.length > 0 || recommendation !== null
    || METRIC_DEFINITIONS.some(({ metric }) => metrics[metric].justification.length > 0
      || metrics[metric].score !== thresholds[metric]);
  const [basisConflict, setBasisConflict] = useState(false);
  const [pendingBasis, setPendingBasis] = useState<{
    manifest: SpecPlanningManifest; fence: ValidationSubmissionFence; checklist: ChecklistSpecState;
  } | null>(null);
  const [readinessLoading, setReadinessLoading] = useState(true);
  const [readinessRefreshKey, setReadinessRefreshKey] = useState(0);
  const [unifiedResult, setUnifiedResult] = useState<SpecValidationReportResult | null>(null);
  const [pendingReport, setPendingReport] = useState<SpecValidationReportResult | null>(null);
  const reportBasis = useRef<SpecValidationReportResult | null>(null);
  const [checklistDraft, setChecklistDraft] = useState<Record<string, {
    outcome: SpecValidationChecklistInput['outcome'] | ''; anchor: string; rationale: string;
  }>>({});
  const [findingsDraft, setFindingsDraft] = useState<SpecReviewFinding[] | null>(null);
  const [qualityDraft, setQualityDraft] = useState<QualitativeDraft | null>(null);
  const [knowledgeDraft, setKnowledgeDraft] = useState<Record<string, { action: '' | 'supersede' | 'coexist'; rationale: string }>>({});
  draftDirty.current ||= Object.keys(checklistDraft).length > 0 || findingsDraft !== null
    || qualityDraft !== null || Object.keys(knowledgeDraft).length > 0;
  const report = unifiedResult?.validation_report;

  const { dialogRef, onKeyDown } = useDialogFocusTrap(true, undefined, restoreFocusFallback);
  const titleId = useId();
  useEscapeToClose(onClose, { canClose: !submitting, priority: 10 });

  useEffect(() => {
    let cancelled = false;
    if (unified) {
      setReadinessLoading(true);
      setSubmissionError(null);
      api.runSpecValidation(specId, { request_id: crypto.randomUUID() })
        .then((result) => {
          if (cancelled) return;
          const next = result.validation_report.planning_manifest;
          if ((next && (next.board_id !== boardId || next.spec_id !== specId))
              || result.validation_report.edition < currentSpecEdition
              || result.validation_report.spec_revision < specVersion) {
            throw new Error('The report does not match the current Spec. Refresh and try again.');
          }
          if (draftDirty.current && reportBasis.current && (
            reportBasis.current.revision !== result.revision
            || JSON.stringify(reportBasis.current.validation_report.planning_manifest) !== JSON.stringify(next)
          )) {
            setPendingReport(result);
            setBasisConflict(true);
            return;
          }
          reportBasis.current = result;
          setUnifiedResult(result);
          setPendingReport(null);
          setBasisConflict(false);
        })
        .catch((error: unknown) => {
          if (cancelled) return;
          setPendingReport(null);
          setBasisConflict(true);
          setSubmissionError(error instanceof Error ? error.message : 'Validation report could not be loaded.');
        })
        .finally(() => { if (!cancelled) setReadinessLoading(false); });
      return () => { cancelled = true; };
    }
    if (!canReadChecklist) {
      setChecklistState(null);
      setSubmissionFence(null);
      planningManifest.current = null;
      setReadinessLoading(false);
      setSubmissionError(
        'Validation readiness cannot be verified with the current permissions.',
      );
      return () => { cancelled = true; };
    }
    setReadinessLoading(true);
    setPendingBasis(null);
    setSubmissionError(null);
    Promise.all([
      api.getSpecChecklistState(boardId, specId),
      api.getValidationCycle('spec', specId, { includePrevious: false }),
    ])
      .then(([resolvedChecklist, cycle]) => {
        if (cancelled) return;
        const fence = cycle.subject_type === 'spec'
          ? cycle.submission_fence
          : undefined;
        const manifest = cycle.subject_type === 'spec' ? cycle.planning_manifest : undefined;
        if (
          cycle.subject_type !== 'spec'
          || cycle.subject_id !== specId
          || cycle.edition !== currentSpecEdition
          || !cycle.visible_sections.includes('spec_validation')
          || !fence
          || !manifest
          || manifest.board_id !== boardId
          || manifest.spec_id !== specId
          || manifest.edition !== currentSpecEdition
          || manifest.spec_version !== specVersion
          || fence.expected_validation_edition
            !== currentSpecEdition
          || fence.expected_subject_version !== specVersion
        ) {
          throw new Error(
            'The validation cycle changed. Refresh the Spec before submitting.',
          );
        }
        if (planningManifest.current && draftDirty.current
            && JSON.stringify(planningManifest.current) !== JSON.stringify(manifest)) {
          setPendingBasis({ manifest, fence, checklist: resolvedChecklist });
          setBasisConflict(true);
          setSubmissionError('Planning inputs changed while you were editing. Your draft has been preserved; review the current Spec before submitting.');
          return;
        }
        setChecklistState(resolvedChecklist);
        setSubmissionFence(fence);
        planningManifest.current = manifest;
        setBasisConflict(false);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setChecklistState(null);
        setBasisConflict(true);
        if (!draftDirty.current) {
          setSubmissionFence(null);
          planningManifest.current = null;
        }
        setSubmissionError(
          error instanceof Error
            ? error.message
            : 'Validation readiness could not be verified.',
        );
      })
      .finally(() => {
        if (!cancelled) setReadinessLoading(false);
      });
    return () => { cancelled = true; };
  }, [
    api,
    boardId,
    canReadChecklist,
    currentSpecEdition,
    readinessRefreshKey,
    refreshKey,
    specId,
    specVersion,
    unified,
  ]);

  const checklistReady =
    checklistState !== null
    && (
      checklistState.binding.mode !== 'blocking'
      || (
        checklistState.subject.spec_edition === currentSpecEdition
        && checklistState.current_receipt?.spec_edition === currentSpecEdition
        && checklistState.gate.allowed
      )
    );
  const fenceReady = submissionFence !== null && planningManifest.current !== null && !basisConflict;
  const justificationsReady = METRIC_DEFINITIONS.every(
    ({ metric }) => metrics[metric].justification.trim().length
      >= MIN_JUSTIFICATION_LENGTH,
  );
  const pinpointsReady = pinpoints.every((pinpoint) => (
    pinpoint.detail.trim().length > 0
    && pinpoint.metrics.length > 0
    && pinpoint.excerpt.trim().length > 0
    && pinpoint.recommendation.trim().length > 0
    && (
      pinpoint.anchor_type === 'whole_artifact'
      || Boolean(pinpoint.anchor_ref?.trim())
    )
  ));
  const violations = METRIC_DEFINITIONS.filter(({ metric, direction }) => (
    direction === 'min'
      ? metrics[metric].score < thresholds[metric]
      : metrics[metric].score > thresholds[metric]
  ));
  const outcomePasses = violations.length === 0 && recommendation === 'approve';
  const showAssessment = !unified;
  const showReview = unified && Boolean(report?.review_required || report?.review_findings?.some(f => f.severity === 'blocking'));
  const quality = report?.qualitative_review;
  const showQuality = unified && report?.assessment_required && quality;
  const savedQuality = quality?.current ? quality.dimensions : null;
  const qualityFields: QualitativeDraft = qualityDraft ?? (savedQuality
    ? Object.fromEntries(qualitativeDimensions.map(key => [key, {
      score: String(savedQuality[key].score), justification: savedQuality[key].justification,
    }])) : {});
  const qualityReady = qualitativeDimensions.every(key => {
    const item = qualityFields[key];
    return item && /^(\d|[1-9]\d|100)$/.test(item.score) && item.justification.trim().length >= MIN_JUSTIFICATION_LENGTH;
  });
  const qualityPasses = quality && qualitativeDimensions.every(key => {
    const score = Number(qualityFields[key]?.score);
    return key === 'ambiguity' ? score <= quality.thresholds[key] : score >= quality.thresholds[key];
  });
  const findings = findingsDraft ?? report?.review_findings ?? [];
  const findingsReady = findings.every(f => f.detail.trim() && f.remediation.trim());
  const checklistItems = report?.checklist_items ?? [];
  const unifiedChecklistReady = checklistItems.every(({ item_id, allow_na }) => {
    const draft = checklistDraft[item_id];
    return draft?.outcome && draft.anchor.trim()
      && (draft.outcome !== 'not_applicable' || allow_na && draft.rationale.trim());
  });
  const knowledgePending = report?.knowledge_review?.findings.filter(item => !item.resolution) ?? [];
  const knowledgeResolutions = knowledgePending.flatMap(item => {
    const entry = knowledgeDraft[item.id];
    return entry?.action && entry.rationale.trim() ? [{ finding_id: item.id, action: entry.action, rationale: entry.rationale.trim() }] : [];
  });
  const reviewReady = (showReview || Boolean(showQuality)) && (!showReview || findingsReady) && (!showQuality || qualityReady);
  const canSubmitUnified = (
    report?.planning_manifest
    && (reviewReady || report.next_action === 'conclude_validation' || checklistItems.length > 0 && unifiedChecklistReady || knowledgeResolutions.length > 0)
    && !basisConflict
  );
  const canSubmitLegacy =
    justificationsReady
    && pinpointsReady
    && (!includeDecomposition || (canSubmitDecomposition && decompositionReady(decomposition)))
    && recommendation !== null
    && checklistReady
    && fenceReady;
  const canSubmit = (unified ? canSubmitUnified : canSubmitLegacy) && !readinessLoading && !submitting;

  const handleSubmit = async () => {
    if (!canSubmit) return;
    setSubmitting(true);
    setSubmissionError(null);
    const assessment: SpecValidationAssessmentInput = {
      confidence: metrics.confidence.score,
      confidence_justification: metrics.confidence.justification.trim(),
      clarity: metrics.clarity.score,
      clarity_justification: metrics.clarity.justification.trim(),
      assertiveness: metrics.assertiveness.score,
      assertiveness_justification: metrics.assertiveness.justification.trim(),
      decidability: metrics.decidability.score,
      decidability_justification: metrics.decidability.justification.trim(),
      ambiguity: metrics.ambiguity.score,
      ambiguity_justification: metrics.ambiguity.justification.trim(),
      pinpoints: pinpoints.map(({ key: _key, ...pinpoint }) => ({
        ...pinpoint,
        rationale: pinpoint.rationale?.trim() || undefined,
        anchor_ref: pinpoint.anchor_type === 'whole_artifact'
          ? null
          : pinpoint.anchor_ref?.trim() || null,
        detail: pinpoint.detail.trim(),
      })),
      recommendation: recommendation!,
    };
    const requestKey = (request: object) => {
      const body = JSON.stringify({ specId, ...request });
      if (submissionAttempt.current?.body !== body) {
        submissionAttempt.current = { body, key: crypto.randomUUID() };
      }
      return submissionAttempt.current.key;
    };
    try {
      if (unified && report?.planning_manifest && unifiedResult) {
        const qualitativeAssessment = showQuality && reviewReady
          ? Object.fromEntries(qualitativeDimensions.map(key => [key, {
            score: Number(qualityFields[key]!.score), justification: qualityFields[key]!.justification.trim(),
          }])) as SpecQualitativeAssessment : null;
        const checklist = checklistItems.flatMap(({ item_id }) => {
          const item = checklistDraft[item_id];
          return item?.outcome ? [{
            item_id, outcome: item.outcome, anchor: item.anchor.trim(), rationale: item.rationale.trim() || undefined,
          }] : [];
        });
        const request = {
          expected_revision: unifiedResult.revision,
          validation: {
            expected_planning_manifest: report.planning_manifest,
            ...(showReview && reviewReady ? { findings: findings.map(f => ({ ...f, detail: f.detail.trim(), remediation: f.remediation.trim() })) } : {}),
            ...(qualitativeAssessment ? { qualitative_assessment: qualitativeAssessment } : {}),
            ...(unifiedChecklistReady && checklist.length ? { checklist } : {}),
            ...(knowledgeResolutions.length ? { knowledge_resolutions: knowledgeResolutions } : {}),
          },
        };
        const result = await api.runSpecValidation(specId, { ...request, request_id: requestKey(request) });
        reportBasis.current = result;
        setUnifiedResult(result);
        setFindingsDraft(null);
        setQualityDraft(null);
        setKnowledgeDraft({});
        onValidationChanged?.();
        return;
      }
      if (!submissionFence || !planningManifest.current) return;
      const authored = {
        ...assessment,
        expected_planning_manifest: planningManifest.current,
        expected_validation_edition: submissionFence.expected_validation_edition,
        expected_spec_version: submissionFence.expected_subject_version,
        expected_head_revision: submissionFence.expected_head_revision,
        ...(includeDecomposition && canSubmitDecomposition ? { decomposition } : {}),
      };
      const result = await api.submitSpecValidation(specId, { ...authored, idempotency_key: requestKey(authored) });
      if (!result.is_current || result.validation_edition !== currentSpecEdition) {
        throw new Error(
          'The submitted validation was not accepted as the current edition result.',
        );
      }
      toast.success(result.spec_status === 'validated'
        ? 'Planning validated' : 'Assessment recorded. Planning still needs attention.');
      onSubmitted?.(result);
      onClose();
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : 'Submission failed';
      setSubmissionError(message);
      if (unified && error instanceof AuthenticatedFetchError && error.status === 409
          && ['transition_revision_changed', 'spec_validation_source_changed'].includes(error.code ?? '')) {
        setReadinessRefreshKey(value => value + 1);
      }
      toast.error('Validation blocked');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={`${titleId}-subject`}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl bg-white shadow-2xl dark:bg-gray-900"
      >
        <div className="flex items-center justify-between border-b border-gray-200 px-6 py-4 dark:border-gray-700">
          <div>
            <h2 id={titleId} className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-white">
              <Shield size={16} aria-hidden="true" />
              {unified ? 'Spec Validation' : 'Conclude planning validation'}
            </h2>
            <p id={`${titleId}-subject`} className="mt-0.5 max-w-md truncate text-xs text-gray-500 dark:text-gray-400">
              {specTitle} · Edition {currentSpecEdition}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close validation form"
            className="rounded p-1 text-gray-400 hover:text-gray-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 disabled:opacity-50 dark:hover:text-gray-300"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-5 px-6 py-5">
          {unified && <SpecValidationReport
            result={unifiedResult} loading={readinessLoading} submitting={submitting}
            onRefresh={() => setReadinessRefreshKey(value => value + 1)} onOpenItem={onOpenWorkItem}
          />}
          {unified && knowledgePending.length > 0 && <section aria-label="Resolve knowledge findings" className="space-y-3">
            <h3 className="font-semibold">Resolve knowledge findings</h3>
            {knowledgePending.map(item => {
              const draft = knowledgeDraft[item.id] ?? { action: '', rationale: '' };
              const update = (value: typeof draft) => setKnowledgeDraft(old => ({ ...old, [item.id]: value }));
              return <fieldset key={item.id} className="space-y-2 rounded border p-3">
                <legend>{item.decision_title} / {item.prior.title}</legend>
                <label className="block text-sm">Resolution
                  <select className="input w-full" value={draft.action} onChange={event => update({
                    ...draft, action: event.target.value as typeof draft.action,
                  })}>
                    <option value="">Choose after reviewing the sources</option>
                    <option value="supersede">Supersede the prior decision</option>
                    <option value="coexist">Keep both decisions in their respective contexts</option>
                  </select>
                </label>
                <label className="block text-sm">Rationale
                  <textarea className="input w-full" value={draft.rationale} maxLength={2000}
                    onChange={event => update({ ...draft, rationale: event.target.value })} />
                </label>
              </fieldset>;
            })}
          </section>}
          {showReview && (
            <section className="space-y-3">
              <h3 className="font-semibold">Review the Spec</h3>
              <p className="text-sm">Check that the planned work and tests cover the promised behavior. Add any gaps you find.</p>
              {findings.map((finding, index) => (
                <fieldset key={index} className="space-y-2 rounded border p-3">
                  <legend>Finding {index + 1}</legend>
                  <label className="block text-sm">Problem
                    <textarea className="input w-full" value={finding.detail} maxLength={500}
                      onChange={event => setFindingsDraft(findings.map((f, i) => i === index ? { ...f, detail: event.target.value } : f))} />
                  </label>
                  <label className="block text-sm">Correction
                    <textarea className="input w-full" value={finding.remediation} maxLength={1000}
                      onChange={event => setFindingsDraft(findings.map((f, i) => i === index ? { ...f, remediation: event.target.value } : f))} />
                  </label>
                  <label className="block text-sm">Impact
                    <select className="input" value={finding.severity}
                      onChange={event => setFindingsDraft(findings.map((f, i) => i === index ? { ...f, severity: event.target.value as SpecReviewFinding['severity'] } : f))}>
                      <option value="blocking">Blocks start</option>
                      <option value="advisory">Advisory</option>
                    </select>
                  </label>
                  <button type="button" className="btn btn-secondary"
                    onClick={() => setFindingsDraft(findings.filter((_, i) => i !== index))}>Remove finding</button>
                </fieldset>
              ))}
              <button type="button" className="btn btn-secondary" disabled={findings.length >= 25}
                onClick={() => setFindingsDraft([...findings, { detail: '', remediation: '', severity: 'blocking' }])}>Add finding</button>
            </section>
          )}
          {!unified && <section
            className={`rounded-lg border p-3 text-xs ${
              readinessLoading
                ? 'border-surface-200 bg-surface-50 text-surface-500 dark:border-surface-700 dark:bg-surface-900/40 dark:text-surface-400'
                : checklistReady && fenceReady
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/25 dark:text-emerald-200'
                  : 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/25 dark:text-amber-200'
            }`}
            data-testid="spec-validation-checklist-readiness"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-semibold">
                  {readinessLoading
                    ? 'Checking validation readiness…'
                    : checklistReady && fenceReady
                      ? canExecuteChecklist
                        ? 'Current edition is ready'
                        : 'Current edition result is ready'
                      : 'Current edition needs attention'}
                </p>
                {!readinessLoading && checklistState && (
                  <p className="mt-0.5 text-[11px] opacity-80">
                    {checklistState.binding.mode === 'blocking'
                      ? checklistReady
                        ? 'The required checklist result is available for this edition.'
                        : 'No passing checklist result is available for this edition.'
                      : 'The checklist is advisory for this board.'}
                  </p>
                )}
              </div>
              <button
                type="button"
                aria-label="Refresh validation readiness"
                onClick={() => setReadinessRefreshKey((value) => value + 1)}
                disabled={readinessLoading || submitting}
                className="rounded p-1 opacity-70 hover:bg-black/5 hover:opacity-100 disabled:opacity-40 dark:hover:bg-white/10"
              >
                <RefreshCw
                  size={13}
                  className={readinessLoading ? 'animate-spin' : ''}
                  aria-hidden="true"
                />
              </button>
            </div>
          </section>}

          {basisConflict && <section role="alert" className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
            <p>Your draft is preserved against its original planning inputs. Review the current plan and results before accepting the new basis.</p>
            {typeof submissionError === 'string' && <p>{submissionError}</p>}
            {pendingBasis && <>
              <p>Current plan: Edition {pendingBasis.manifest.edition}. Your scores and justifications will not be changed automatically.</p>
              <button type="button" className="btn btn-secondary" disabled={readinessLoading || submitting}
                onClick={() => {
                  planningManifest.current = pendingBasis.manifest;
                  setSubmissionFence(pendingBasis.fence); setChecklistState(pendingBasis.checklist);
                  setPendingBasis(null); setBasisConflict(false); setSubmissionError(null);
                  submissionAttempt.current = null;
                }}>I reviewed the current plan — use this basis</button>
            </>}
            {pendingReport && <button type="button" className="btn btn-secondary" disabled={readinessLoading || submitting}
              onClick={() => {
                reportBasis.current = pendingReport;
                setUnifiedResult(pendingReport);
                setPendingReport(null);
                setBasisConflict(false);
                setSubmissionError(null);
                submissionAttempt.current = null;
              }}>I reviewed the current plan — use this basis</button>}
          </section>}

          {showQuality && <QualitativeAssessmentFields review={showQuality} draft={qualityFields}
            disabled={submitting} onChange={setQualityDraft} />}
          {showAssessment && <section className="space-y-3" aria-labelledby="spec-validation-metrics-title">
            <div>
              <h3 id="spec-validation-metrics-title" className="text-sm font-semibold text-gray-900 dark:text-white">
                Assessment scores
              </h3>
              <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                Every score requires a concise justification. All metrics use a 0–100 scale.
              </p>
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
              {METRIC_DEFINITIONS.map((definition) => (
                <MetricAssessmentField
                  key={definition.metric}
                  definition={definition}
                  value={metrics[definition.metric]}
                  threshold={thresholds[definition.metric]}
                  disabled={submitting}
                  onChange={(patch) => setMetrics((current) => ({
                    ...current,
                    [definition.metric]: {
                      ...current[definition.metric],
                      ...patch,
                    },
                  }))}
                />
              ))}
            </div>
          </section>}

          {unified && report?.status === 'needs_input' && report.decomposition_required && <section className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700" aria-label="Decomposition">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Decomposition</h3>
            <SpecDecompositionFields value={decomposition} onChange={setDecomposition} disabled={submitting} />
          </section>}
          {!unified && <section className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700" aria-label="Decomposition contribution">
            <p className="text-xs text-gray-600 dark:text-gray-300">Existing Current decomposition opinions retain their authors and are checked at conclusion. You do not need to repeat them.</p>
            {canSubmitDecomposition && <label className="flex items-center gap-2 text-xs font-medium text-gray-800 dark:text-gray-100">
              <input type="checkbox" checked={includeDecomposition} disabled={submitting}
                onChange={event => setIncludeDecomposition(event.target.checked)} />
              Include my decomposition opinion
            </label>}
            {includeDecomposition && canSubmitDecomposition && <SpecDecompositionFields value={decomposition} onChange={setDecomposition} disabled={submitting} />}
          </section>}

          {checklistItems.length > 0 && <section className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700" aria-label="Checklist">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Checklist</h3>
            {checklistItems.map(item => {
              const draft = checklistDraft[item.item_id] ?? { outcome: '', anchor: '', rationale: '' };
              const update = (patch: Partial<typeof draft>) => setChecklistDraft(current => ({
                ...current, [item.item_id]: { ...draft, ...patch },
              }));
              return <fieldset key={item.item_id} disabled={submitting} className="space-y-2 rounded-lg border border-gray-200 p-3 text-xs dark:border-gray-700">
                <legend className="px-1 font-semibold">{item.title}</legend>
                <p className="text-gray-600 dark:text-gray-300">{item.description}</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <label className="grid gap-1">Result
                    <select className="input" value={draft.outcome} onChange={event => update({ outcome: event.target.value as typeof draft.outcome })}>
                      <option value="">Choose a result</option>
                      <option value="pass">Pass</option>
                      <option value="fail">Fail</option>
                      {item.allow_na && <option value="not_applicable">Not applicable</option>}
                    </select>
                  </label>
                  <label className="grid gap-1">Evidence reference
                    <input className="input" value={draft.anchor} onChange={event => update({ anchor: event.target.value })} />
                  </label>
                </div>
                <label className="grid gap-1">{draft.outcome === 'not_applicable' ? 'Required rationale' : 'Optional rationale'}
                  <textarea className="input" rows={2} value={draft.rationale} onChange={event => update({ rationale: event.target.value })} />
                </label>
              </fieldset>;
            })}
          </section>}

          {showAssessment && <>
          <section className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700" aria-labelledby="spec-validation-pinpoints-title">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 id="spec-validation-pinpoints-title" className="text-sm font-semibold text-gray-900 dark:text-white">
                  Pinpoint findings
                </h3>
                <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                  Optionally locate a problem and tag it with the metric it affects.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPinpoints((current) => [...current, newPinpoint()])}
                disabled={submitting}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-violet-300 bg-white px-3 py-1.5 text-xs font-semibold text-violet-700 hover:bg-violet-50 disabled:opacity-50 dark:border-violet-700 dark:bg-gray-900 dark:text-violet-200"
              >
                <Plus size={13} aria-hidden="true" /> Add pinpoint
              </button>
            </div>
            {pinpoints.map((pinpoint, index) => (
              <fieldset key={pinpoint.key} className="space-y-3 rounded-lg border border-gray-200 bg-gray-50/70 p-3 dark:border-gray-700 dark:bg-gray-800/50">
                <legend className="px-1 text-xs font-semibold text-gray-700 dark:text-gray-200">
                  Pinpoint {index + 1}
                </legend>
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-xs font-medium text-gray-700 dark:text-gray-200">
                    Dimensions
                    <select multiple
                      aria-label={`Pinpoint ${index + 1} dimensions`}
                      value={pinpoint.metrics}
                      onChange={(event) => setPinpoints((current) => current.map((item) => item.key === pinpoint.key
                        ? { ...item, metrics: Array.from(event.target.selectedOptions, option => option.value as SpecValidationMetric) }
                        : item))}
                      className="mt-1 block w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
                    >
                      {METRIC_DEFINITIONS.map(({ metric, label }) => <option key={metric} value={metric}>{label}</option>)}
                    </select>
                  </label>
                  <label className="text-xs font-medium text-gray-700 dark:text-gray-200">
                    Location type
                    <select
                      aria-label={`Pinpoint ${index + 1} location type`}
                      value={pinpoint.anchor_type}
                      onChange={(event) => setPinpoints((current) => current.map((item) => item.key === pinpoint.key
                        ? {
                            ...item,
                            anchor_type: event.target.value as QualityFindingAnchorType,
                            anchor_ref: event.target.value === 'whole_artifact' ? null : item.anchor_ref,
                          }
                        : item))}
                      className="mt-1 block min-h-9 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
                    >
                      {ANCHOR_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                    </select>
                  </label>
                  <label className="text-xs font-medium text-gray-700 dark:text-gray-200">
                    Location reference
                    <input
                      aria-label={`Pinpoint ${index + 1} location reference`}
                      value={pinpoint.anchor_ref ?? ''}
                      disabled={pinpoint.anchor_type === 'whole_artifact'}
                      onChange={(event) => setPinpoints((current) => current.map((item) => item.key === pinpoint.key
                        ? { ...item, anchor_ref: event.target.value }
                        : item))}
                      placeholder={pinpoint.anchor_type === 'structured_child' ? 'Requirement ID' : 'Field or item ID'}
                      className="mt-1 block min-h-9 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 disabled:bg-gray-100 disabled:text-gray-400 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100 dark:disabled:bg-gray-800"
                    />
                  </label>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {(['kind', 'severity'] as const).map(field => <label key={field} className="text-xs font-medium capitalize">{field}
                    <select aria-label={`Pinpoint ${index + 1} ${field}`} value={pinpoint[field]}
                      onChange={event => setPinpoints(current => current.map(item => item.key === pinpoint.key ? { ...item, [field]: event.target.value } : item))}
                      className="mt-1 block min-h-9 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100">
                      {(field === 'kind' ? ['problem', 'opportunity'] : ['low', 'medium', 'high', 'critical']).map(value => <option key={value} value={value}>{value}</option>)}
                    </select>
                  </label>)}
                </div>
                {(['excerpt', 'rationale', 'recommendation'] as const).map(field => <label key={field} className="block text-xs font-medium">
                  {field === 'excerpt' ? 'Verbatim excerpt' : field === 'rationale' ? 'Rationale — why this matters and its impact' : 'Recommended action'}
                  <textarea aria-label={`Pinpoint ${index + 1} ${field}`} value={pinpoint[field] ?? ''} maxLength={1000} rows={2}
                    onChange={event => setPinpoints(current => current.map(item => item.key === pinpoint.key ? { ...item, [field]: event.target.value } : item))}
                    className="mt-1 block w-full rounded border border-gray-300 bg-white p-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100" />
                </label>)}
                <label className="block text-xs font-medium text-gray-700 dark:text-gray-200">
                  Identified issue
                  <textarea
                    aria-label={`Pinpoint ${index + 1} detail`}
                    maxLength={1000}
                    value={pinpoint.detail}
                    onChange={(event) => setPinpoints((current) => current.map((item) => item.key === pinpoint.key
                      ? { ...item, detail: event.target.value }
                      : item))}
                    rows={2}
                    placeholder="Describe the problem at this location"
                    className="mt-1 block w-full rounded border border-gray-300 bg-white p-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
                  />
                </label>
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setPinpoints((current) => current.filter((item) => item.key !== pinpoint.key))}
                    className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-700 dark:text-red-400"
                  >
                    <Trash2 size={13} aria-hidden="true" /> Remove pinpoint
                  </button>
                </div>
              </fieldset>
            ))}
          </section>

          <section className="space-y-2 border-t border-gray-200 pt-4 dark:border-gray-700" aria-labelledby="spec-validation-recommendation-title">
            <h3 id="spec-validation-recommendation-title" className="text-sm font-semibold text-gray-900 dark:text-white">
              Recommendation
            </h3>
            <div className="grid grid-cols-2 gap-3">
              {(['approve', 'reject'] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={recommendation === option}
                  onClick={() => setRecommendation(option)}
                  className={`flex min-h-10 items-center justify-center gap-2 rounded-lg border-2 px-3 text-sm font-semibold transition-colors ${
                    recommendation === option
                      ? option === 'approve'
                        ? 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/30 dark:text-emerald-200'
                        : 'border-red-500 bg-red-50 text-red-700 dark:bg-red-950/30 dark:text-red-200'
                      : 'border-gray-200 text-gray-600 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-gray-800'
                  }`}
                >
                  {option === 'approve' ? <Check size={14} /> : <X size={14} />}
                  {option === 'approve' ? 'Approve' : 'Reject'}
                </button>
              ))}
            </div>
          </section>

          <section className={`rounded-lg border p-3 text-xs ${
            outcomePasses
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/25 dark:text-emerald-200'
              : 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/25 dark:text-amber-200'
          }`} aria-label="Validation outcome preview">
            <p className="font-semibold">
              Spec quality preview: {outcomePasses ? 'Pass' : 'Needs attention'}
            </p>
            {violations.length > 0 && (
              <ul className="mt-1 list-inside list-disc space-y-0.5">
                {violations.map(({ metric, label, direction }) => (
                  <li key={metric}>
                    {label} is {metrics[metric].score}; {direction === 'min' ? 'minimum' : 'maximum'} is {thresholds[metric]}.
                  </li>
                ))}
              </ul>
            )}
            {!justificationsReady && (
              <p className="mt-1">Every metric needs a justification of at least {MIN_JUSTIFICATION_LENGTH} characters.</p>
            )}
            {!pinpointsReady && (
              <p className="mt-1">Complete every pinpoint detail and required location reference.</p>
            )}
          </section>

          <p className="text-[11px] text-gray-500 dark:text-gray-400">
            This records your assessment for Edition {currentSpecEdition}. Promotion also requires every applicable planning gate. Earlier results remain in history.
          </p>
          </>}

          {submissionError && !basisConflict && <ValidationErrorDisplay error={submissionError} />}
          {!unified && !checklistReady && !readinessLoading && (
            <div className="rounded border border-amber-200 bg-amber-50 p-2 text-[10px] text-amber-800 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200">
              Complete the blocking checklist for this edition before submitting validation.
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 border-t border-gray-200 bg-gray-50 px-6 py-3 dark:border-gray-700 dark:bg-gray-800">
          <button
            type="button"
            onClick={onClose}
            className="rounded px-4 py-1.5 text-sm text-gray-700 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-gray-700"
            disabled={submitting}
          >
            {unified ? 'Close' : 'Cancel'}
          </button>
          {(!unified || showReview || showQuality || checklistItems.length > 0 || knowledgePending.length > 0
            || report?.next_action === 'conclude_validation') && <button
            type="button"
            onClick={() => void handleSubmit()}
            disabled={!canSubmit}
            className="inline-flex items-center gap-1.5 rounded bg-violet-600 px-4 py-1.5 text-sm text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:bg-gray-400"
          >
            <Check size={14} aria-hidden="true" />
            {submitting ? 'Submitting…' : unified && (report?.status === 'blocked' ||
              showQuality && !qualityPasses ||
              findings.some(f => f.severity === 'blocking') || showReview && !unifiedChecklistReady)
              ? 'Save review' : 'Conclude planning validation'}
          </button>}
        </div>
      </div>
    </div>
  );
}

interface MetricAssessmentFieldProps {
  definition: (typeof METRIC_DEFINITIONS)[number];
  value: MetricDraft;
  threshold: number;
  disabled: boolean;
  onChange: (patch: Partial<MetricDraft>) => void;
}

function MetricAssessmentField({
  definition,
  value,
  threshold,
  disabled,
  onChange,
}: MetricAssessmentFieldProps) {
  const passes = definition.direction === 'min'
    ? value.score >= threshold
    : value.score <= threshold;
  const remaining = Math.max(
    0,
    MIN_JUSTIFICATION_LENGTH - value.justification.trim().length,
  );
  const inputId = `spec-validation-${definition.metric}`;

  return (
    <fieldset
      className={`space-y-2 rounded-lg border p-3 ${
        passes
          ? 'border-emerald-200 bg-emerald-50/40 dark:border-emerald-900 dark:bg-emerald-950/15'
          : 'border-red-200 bg-red-50/40 dark:border-red-900 dark:bg-red-950/15'
      }`}
      data-testid={`spec-validation-metric-${definition.metric}`}
    >
      <legend className="sr-only">{definition.label}</legend>
      <div className="flex items-start justify-between gap-3">
        <div>
          <label htmlFor={inputId} className="text-sm font-semibold text-gray-900 dark:text-white">
            {definition.label}
          </label>
          <p className="mt-0.5 text-[11px] leading-4 text-gray-500 dark:text-gray-400">
            {definition.description}
          </p>
        </div>
        <span className="shrink-0 font-mono text-sm font-semibold text-gray-900 dark:text-white">
          {value.score}/100
        </span>
      </div>
      <input
        id={inputId}
        aria-label={`${definition.label} score`}
        type="range"
        min={0}
        max={100}
        value={value.score}
        disabled={disabled}
        onChange={(event) => onChange({ score: Number(event.target.value) })}
        className="w-full accent-violet-500"
      />
      <div className={`flex items-center gap-1 text-[10px] font-medium ${
        passes
          ? 'text-emerald-700 dark:text-emerald-300'
          : 'text-red-700 dark:text-red-300'
      }`}>
        {passes ? <Check size={11} aria-hidden="true" /> : <AlertCircle size={11} aria-hidden="true" />}
        {definition.direction === 'min' ? 'Minimum' : 'Maximum'} {threshold}
      </div>
      <label className="block text-xs font-medium text-gray-700 dark:text-gray-200">
        {definition.label} justification
        <textarea
          aria-label={`${definition.label} justification`}
          value={value.justification}
          disabled={disabled}
          onChange={(event) => onChange({ justification: event.target.value })}
          rows={2}
          placeholder={`Explain the ${definition.label.toLowerCase()} score`}
          className="mt-1 block w-full rounded border border-gray-300 bg-white p-2 text-xs text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
        />
      </label>
      <p className={`text-right text-[10px] ${remaining > 0 ? 'text-amber-600 dark:text-amber-300' : 'text-gray-400'}`}>
        {remaining > 0 ? `${remaining} more characters required` : `${value.justification.trim().length} characters`}
      </p>
    </fieldset>
  );
}
