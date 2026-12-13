import { useBoardRuntimeActivation } from '@/hooks/useBoardRuntimeActivation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { useDashboardApi } from '@/services/api';
import { AuthenticatedFetchError } from '@/lib/authFetch';
import { READINESS_CHANGED } from '@/lib/readinessEvents';
import { PulseLoader } from '@/components/shared/PulseLoader';
import { ProgressRing } from '@/components/shared/ProgressRing';
import { ContextualHelpLink } from '@/components/help/ContextualHelpLink';
import { DeliveryEvidenceDetails } from '@/components/code-traceability/DeliveryEvidencePanel';
import { ScopeProgressPanel } from '@/components/code-traceability/ScopeProgressPanel';
import { ProgressStatusBadge, type ProgressStatusTone } from '@/components/code-traceability/ProgressStatusBadge';
import { taskDeliveryReasons } from '@/components/code-traceability/taskDeliveryDiagnosisCopy';
import { isRetriableReadinessError, ReadinessContractError } from '@/components/code-traceability/readinessTransport';
import type { ReadinessSpecLocation } from '@/components/code-traceability/readinessNavigation';
import { isPersistedReadinessProjection, type PersistedReadinessProjection } from '@/types/delivery-readiness';
import { isDeliverySummary } from '@/types/delivery-summary';
import type { ScopeProgressMetric, ScopeRequirementProgressItem } from '@/types/scope-progress';
import type { CoverageGraphMode, CoverageSection, SpecCoverageResponse } from './specCoverageTypes';

const dimensions: [string, string, string, CoverageSection][] = [
  ['Acceptance criteria → scenarios', 'ac_covered', 'ac_total', 'tests'],
  ['Functional requirements → rules', 'fr_covered', 'fr_total', 'rules'],
  ['Rules → Cards', 'brs_linked', 'brs_total', 'rules'],
  ['API contracts → Cards', 'contracts_linked', 'contracts_total', 'contracts'],
  ['Technical requirements → Cards', 'trs_linked', 'trs_total', 'trs'],
  ['Decision verification plans', 'decisions_planned', 'decisions_total', 'decisions'],
  ['Integration requirements → Cards', 'irs_linked', 'irs_total', 'irs'],
  ['Observability requirements → Cards', 'ors_linked', 'ors_total', 'ors'],
];
const observations = { observed: 'Observed', observed_expected: 'Expected relation observed',
  graph_only: 'Graph observation only; not confirmed by this source comparison',
  not_found_in_projection: 'Not found in the available projection' };
const button = 'inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-lg border border-gray-200 bg-white px-3 text-xs font-medium text-gray-700 shadow-sm transition-colors hover:bg-gray-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700';
const groupLabels = { delivered: 'Delivered', in_progress: 'In progress', pending: 'Pending', optional_or_waived: 'Optional / Waived' };
const detailTitles = {
  planning: 'Planning coverage',
  implementation: 'Implementation proof',
  verification: 'Verification proof',
};
type CoverageDetail = keyof typeof detailTitles;
type Snapshot<T> = { value?: T; loading: boolean; error?: string; previous?: boolean; denied?: boolean };

/** One read per explicit revision; no timer, automatic retry or focus polling. */
function useSnapshot<T>(api: unknown, revision: string, enabled: boolean,
  read: (signal: AbortSignal) => Promise<T>, label: string) {
  const [stored, setStored] = useState<{ api: unknown; state: Snapshot<T> }>();
  useEffect(() => {
    if (!enabled) { setStored(undefined); return; }
    const controller = new AbortController();
    setStored(old => ({ api, state: { value: old && old.api === api ? old.state.value : undefined,
      loading: true, previous: Boolean(old && old.api === api && old.state.value) } }));
    void read(controller.signal).then(value => {
      if (!controller.signal.aborted) setStored({ api, state: { value, loading: false } });
    }).catch(failure => {
      if (controller.signal.aborted) return;
      setStored(old => {
        const value = isRetriableReadinessError(failure) && old && old.api === api ? old.state.value : undefined;
        return { api, state: { value, loading: false, previous: Boolean(value),
          denied: failure instanceof AuthenticatedFetchError && [401, 403, 404].includes(failure.status),
          error: failure instanceof AuthenticatedFetchError && [401, 403, 404].includes(failure.status)
            ? `${label} is unavailable with your current access.`
            : `${label} could not be confirmed. Use Refresh in the Spec modal to try again.` } };
      });
    });
    return () => controller.abort();
  }, [api, revision, enabled, read, label]);
  return enabled && stored && stored.api === api ? stored.state : { loading: enabled } as Snapshot<T>;
}
function ratio(covered: unknown, total: unknown) {
  return typeof covered === 'number' && typeof total === 'number'
    && Number.isFinite(covered) && Number.isFinite(total) && covered >= 0 && total >= covered
    ? { covered, total, percent: total ? Math.round(covered / total * 100) : null } : null;
}
function recordedRatio(metric?: ScopeProgressMetric) {
  return metric ? {
    covered: metric.completed, total: metric.total, percent: typeof metric.percent === 'number' ? metric.percent : null,
  } : null;
}
function CoverageBar({ label, covered, total }: { label: string; covered: number; total: number }) {
  return <div role="progressbar" aria-label={label} aria-valuenow={covered} aria-valuemin={0} aria-valuemax={total}
    className="my-3 h-2 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-700">
    <div className="h-full rounded-full bg-indigo-500" style={{ width: `${covered / total * 100}%` }} />
  </div>;
}
function Meter({ label, value, description, emptyLabel = 'Unavailable', zeroLabel = 'No items', onOpen }: {
  label: string; value: ReturnType<typeof ratio>; description: string; emptyLabel?: string; zeroLabel?: string;
  onOpen: () => void }) {
  const counts = value && value.total > 0 ? `${value.covered} of ${value.total}` : undefined;
  const status = value?.total === 0 ? zeroLabel : emptyLabel;
  return <div className="relative rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-800">
    <div className="flex flex-col items-center gap-2 text-center">
      <p className="text-sm font-medium text-gray-600 dark:text-gray-300">{label}</p>
      <ProgressRing label={label} percent={value?.percent ?? null}
        counts={value && value.total > 0 ? { completed: value.covered, total: value.total } : undefined}
        description={counts} />
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {value?.percent == null ? [status, counts].filter(Boolean).join(' · ') : counts}
      </p>
      <p className="text-xs text-gray-500 dark:text-gray-400">{description}</p>
    </div>
    <button type="button" aria-label={`View ${label} details`}
      title={`View ${label} details`} onClick={onOpen}
      className="absolute inset-0 cursor-pointer rounded-xl hover:bg-gray-500/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-500" />
  </div>;
}
const phaseStates: Record<string, [string, ProgressStatusTone]> = {
  satisfied: ['Implemented', 'success'], missing: ['Pending', 'pending'], partial: ['Partial', 'warning'],
  failed: ['Failed', 'danger'], stale: ['Needs recheck', 'warning'], conflict: ['Needs clarification', 'warning'],
  waived: ['Waived · no proof credit', 'neutral'], not_applicable: ['Not applicable', 'neutral'], unknown: ['Unknown', 'neutral'],
  reported: ['Implemented · reported', 'success'], verified: ['Verified', 'success'],
  waiting: ['Awaiting implementation', 'pending'], blocked: ['Blocked', 'warning'],
  not_required: ['Not required', 'neutral'],
};

function RequirementPhase({ state, verification = false }: { state: string; verification?: boolean }) {
  const [label, tone] = state === 'pending' ? [verification ? 'Awaiting evidence' : 'Pending', 'pending'] as const
    : phaseStates[state] ?? phaseStates.unknown;
  return <ProgressStatusBadge label={verification && state === 'satisfied' ? 'Verified' : label} tone={tone} />;
}
function recordedImpact(item: ScopeRequirementProgressItem) {
  if (!item.criterion_ids.length) return item.implementation === 'not_required'
    ? 'No required Task contribution.' : 'No implementing criteria are linked.';
  const count = (total: number, singular: string, plural = `${singular}s`) => `${total} ${total === 1 ? singular : plural}`;
  return `${count(item.criterion_ids.length, 'criterion', 'criteria')} · ${count(item.scenario_ids.length, 'scenario')}`;
}
function impact(unit: PersistedReadinessProjection['units'][number]) {
  const codes = [...new Set([...unit.implementation_reason_codes, ...unit.verification_reason_codes])];
  const known = codes.map(code => taskDeliveryReasons[code]).filter(Boolean);
  if (known.length) return { reason: known.map(row => row.reason).join(' '), next: [...new Set(known.map(row => row.next))].join(' ') };
  if (codes.length) return { reason: 'The assessment needs further review.', next: 'Inspect the recorded findings in Repository evidence.' };
  if (unit.implementation_state === 'satisfied' && unit.verification_state === 'satisfied')
    return { reason: 'Implementation and verification evidence are recorded.', next: 'Review task completion separately.' };
  return { reason: 'The recorded phase status is shown for this requirement.', next: 'Check the recorded implementation and verification evidence.' };
}
interface CoverageProps {
  boardId: string; specId: string; revision: string; edition?: number; canCorrect?: CoverageSection[];
  onOpenSection: (section: CoverageSection) => void;
  canReadSummary?: boolean; canReadImplementation?: boolean; skipDeliveryEvidence?: boolean;
  onSkipDeliveryEvidenceChange?: (value: boolean) => void;
  onOpenReadinessSpec?: (location: ReadinessSpecLocation) => void;
  focusExceptionId?: string | null; canManageTaskRequirements?: boolean;
  accessPending?: boolean; initialReadPending?: boolean; requirementTitles?: Record<string, string>;
}
/** Identity/permission changes cannot render a previous scope for even one frame. */
export function SpecCoveragePanel(props: CoverageProps) {
  if (props.accessPending) return <PulseLoader label="Checking Coverage access…" size="sm" />;
  return <CoverageContent key={JSON.stringify([props.boardId, props.specId, props.edition,
    props.canReadSummary ?? true, props.canReadImplementation ?? true])} {...props} />;
}
function CoverageContent({ boardId, specId, revision, edition, canCorrect = [], onOpenSection,
  canReadSummary = true, canReadImplementation = true, skipDeliveryEvidence, onSkipDeliveryEvidenceChange,
  onOpenReadinessSpec, focusExceptionId, canManageTaskRequirements = false, initialReadPending = false, requirementTitles = {} }: CoverageProps) {
  const api = useDashboardApi();
  // Wait for the modal's first coherent snapshot, then keep this view mounted
  // during later refreshes so its selected mode and previous data survive.
  const [started, setStarted] = useState(!initialReadPending);
  useEffect(() => { if (!initialReadPending) setStarted(true); }, [initialReadPending]);
  const [localRevision, setLocalRevision] = useState(0);
  const readRevision = `${revision}:${localRevision}`;
  const [progressRefresh, setProgressRefresh] = useState(0);
  const [detail, setDetail] = useState<CoverageDetail | null>(focusExceptionId && canReadImplementation ? 'implementation' : null);
  const heading = useRef<HTMLHeadingElement>(null);
  const focusOnNavigation = useRef(false);
  const activate = useBoardRuntimeActivation(
    api.activateBoardRuntime, id => id === boardId, () => { /* Report inline without hiding Coverage. */ },
  );
  const mode = useRef<CoverageGraphMode>('summary');
  const [coverage, setCoverage] = useState<{ api: typeof api; state: Snapshot<SpecCoverageResponse>; mode: CoverageGraphMode }>();
  const request = useRef<AbortController>();
  const sequence = useRef(0);
  const state = coverage?.api === api ? coverage.state : { loading: canReadSummary };
  const data = canReadSummary ? state.value : undefined;
  const load = useCallback(async (graphMode: CoverageGraphMode, previous?: SpecCoverageResponse) => {
    request.current?.abort();
    if (!canReadSummary || !started) return;
    const controller = new AbortController(); request.current = controller;
    const id = ++sequence.current;
    setCoverage(old => ({ api, mode: graphMode, state: { value: old?.api === api ? old.state.value : undefined,
      loading: true, previous: Boolean(old?.api === api && old.state.value) } }));
    try {
      if (graphMode === 'detail' && !previous) {
        const ready = await activate(boardId);
        if (controller.signal.aborted || sequence.current !== id) return;
        if (!ready) {
          setCoverage(old => ({ api, mode: graphMode, state: {
            value: old?.api === api ? old.state.value : undefined,
            loading: false, error: 'Graph details could not be prepared. Retry to reconnect.',
          } }));
          return;
        }
      }
      const page = await api.getSpecCoverage(boardId, specId,
        { graph_mode: graphMode, include_graph: graphMode === 'detail', include_delivery: false,
          limit: 200, cursor: previous?.next_cursor }, controller.signal);
      if (controller.signal.aborted || sequence.current !== id) return;
      if (page.subject_ref !== `spec:${specId}` || edition !== undefined && page.edition !== edition
        || previous && (page.edition !== previous.edition
          || page.projection_freshness.source_checkpoint !== previous.projection_freshness.source_checkpoint
          || page.projection_freshness.graph_generation !== previous.projection_freshness.graph_generation))
        throw new ReadinessContractError('Coverage observation changed.');
      setCoverage({ api, mode: graphMode, state: { loading: false,
        value: previous ? { ...page, items: [...previous.items, ...page.items] } : page } });
    } catch (failure) {
      if (controller.signal.aborted || sequence.current !== id) return;
      const status = failure instanceof AuthenticatedFetchError ? failure.status : null;
      setCoverage(old => {
        const retained = isRetriableReadinessError(failure) && old?.api === api ? old.state.value : undefined;
        return { api, mode: graphMode, state: { value: retained, loading: false, previous: Boolean(retained),
          error: status === 403 || status === 401 ? 'Planning and graph details are unavailable with your current access.'
            : status === 404 ? 'Spec not found or unavailable.'
              : status === 409 || failure instanceof ReadinessContractError ? 'The source or graph changed. Use Refresh in the Spec modal to start a new observation.'
                : status === 504 ? 'Coverage took too long to load. Use Refresh in the Spec modal to try again.'
                  : 'Coverage could not be loaded. Use Refresh in the Spec modal to try again.' } };
      });
    }
  }, [api, boardId, specId, edition, canReadSummary, started, activate]);
  useEffect(() => { void load(mode.current); return () => request.current?.abort(); }, [load, readRevision]);
  const readProjection = useCallback(async (signal: AbortSignal) => {
    const value = await api.getPersistedReadinessProjection(boardId, specId, { unitLimit: 250 }, signal);
    if (!isPersistedReadinessProjection(value) || value.scope.board_id !== boardId || value.scope.spec_id !== specId
      || value.scope.card_id !== null || edition !== undefined && value.scope.spec_edition !== edition)
      throw new ReadinessContractError('Delivery assessment scope changed.');
    return value;
  }, [api, boardId, specId, edition]);
  const readiness = useSnapshot(api, readRevision, canReadImplementation && started, readProjection, 'Delivery assessment');
  const readStatus = useCallback(async (signal: AbortSignal) => {
    const value = await api.getDeliverySummary(boardId, specId, { limit: 1 }, signal);
    if (!isDeliverySummary(value) || value.scope.board_id !== boardId || value.scope.spec_id !== specId
      || edition !== undefined && value.scope.spec_edition !== edition)
      throw new ReadinessContractError('Delivery status scope changed.');
    return value;
  }, [api, boardId, specId, edition]);
  const delivery = useSnapshot(api, readRevision, canReadSummary && canReadImplementation && started, readStatus, 'Delivery status');
  const includeRequirements = detail === 'implementation';
  const readProgress = useCallback(async (signal: AbortSignal) => {
    const value = await api.getScopeProgress(boardId, specId, {
      limit: 1, includeRequirements, ...(!includeRequirements ? { summaryOnly: true } : {}),
    }, signal);
    if (value.board_id !== boardId || value.spec_id !== specId || value.card_id !== null)
      throw new ReadinessContractError('Recorded progress scope changed.');
    return value;
  }, [api, boardId, specId, includeRequirements]);
  const progress = useSnapshot(api, `${readRevision}:${progressRefresh}`, canReadImplementation && started, readProgress, 'Recorded progress');
  useEffect(() => {
    if (!canReadImplementation || !started) return;
    const refresh = () => setProgressRefresh(value => value + 1);
    const refreshVisible = () => { if (document.visibilityState === 'visible') refresh(); };
    const timer = includeRequirements ? undefined : window.setInterval(refreshVisible, 15000);
    window.addEventListener(READINESS_CHANGED, refresh);
    document.addEventListener('visibilitychange', refreshVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener(READINESS_CHANGED, refresh);
      document.removeEventListener('visibilitychange', refreshVisible);
    };
  }, [canReadImplementation, includeRequirements, started]);
  function openDetail(next: CoverageDetail) {
    focusOnNavigation.current = true;
    setDetail(next);
  }
  const leavePlanning = useCallback(() => {
    if (mode.current !== 'detail') return;
    mode.current = 'summary';
    if (!data) { void load('summary'); return; }
    request.current?.abort();
    setCoverage(old => old && ({ ...old, mode: 'summary', state: { ...old.state, loading: false, error: undefined } }));
  }, [data, load]);
  function returnToOverview() {
    focusOnNavigation.current = true;
    setDetail(null);
    leavePlanning();
    pageRequest.current?.abort();
    setPaging(false);
  }
  useEffect(() => {
    if (!focusOnNavigation.current) return;
    focusOnNavigation.current = false;
    heading.current?.focus();
    heading.current?.scrollIntoView?.({ block: 'start' });
  }, [detail]);
  const handledFocus = useRef(focusExceptionId);
  useEffect(() => {
    if (focusExceptionId && focusExceptionId !== handledFocus.current && canReadImplementation && detail !== 'implementation') {
      leavePlanning();
      setDetail('implementation');
    }
    handledFocus.current = focusExceptionId;
  }, [focusExceptionId, canReadImplementation, detail, leavePlanning]);
  const [extra, setExtra] = useState<{ api: typeof api; revision: string; base: PersistedReadinessProjection; value: PersistedReadinessProjection }>();
  const [pageFailure, setPageFailure] = useState<{ revision: string; base: PersistedReadinessProjection; message: string; denied: boolean }>();
  const [paging, setPaging] = useState(false);
  const pageRequest = useRef<AbortController>();
  useEffect(() => { pageRequest.current?.abort(); setPaging(false); return () => pageRequest.current?.abort(); }, [api, readRevision, readiness.value]);
  const pageError = pageFailure?.revision === readRevision && pageFailure.base === readiness.value ? pageFailure : undefined;
  const denied = readiness.denied || delivery.denied || pageError?.denied;
  const projection = denied ? undefined : extra?.api === api && extra.revision === readRevision && extra.base === readiness.value ? extra.value : readiness.value;
  const deliveryStatus = denied ? undefined : delivery.value;
  const proof = projection?.summaries.find(row => row.card_id === null);
  const freshness = pageError ? 'unavailable' : readiness.previous ? (readiness.loading ? 'updating' : 'unavailable') : projection?.projection.freshness;
  async function moreRequirements() {
    const base = readiness.value;
    if (!base || !projection?.page.next_cursor || paging || pageError || readiness.loading) return;
    const controller = new AbortController(); pageRequest.current?.abort(); pageRequest.current = controller;
    setPaging(true);
    try {
      const next = await api.getPersistedReadinessProjection(boardId, specId,
        { unitLimit: 250, cursor: projection.page.next_cursor }, controller.signal);
      if (controller.signal.aborted) return;
      if (!isPersistedReadinessProjection(next) || JSON.stringify(next.scope) !== JSON.stringify(projection.scope)
        || next.projection.generation_id !== projection.projection.generation_id
        || next.projection.source_revision !== projection.projection.source_revision
        || next.projection.target_revision !== projection.projection.target_revision
        || next.page.offset <= projection.page.offset || next.page.next_cursor && next.page.next_cursor === projection.page.next_cursor)
        throw new ReadinessContractError('Assessment page changed.');
      const identity = (row: PersistedReadinessProjection['units'][number]) => JSON.stringify([row.card_id, row.kind, row.ref, row.semantic_sha256]);
      const existing = new Set(projection.units.map(identity));
      if (next.units.some(row => existing.has(identity(row)))) throw new ReadinessContractError('Repeated assessment row.');
      setExtra({ api, revision: readRevision, base, value: { ...next, units: [...projection.units, ...next.units] } });
    } catch (failure) {
      if (!controller.signal.aborted) setPageFailure({ revision: readRevision, base,
        denied: failure instanceof AuthenticatedFetchError && [401, 403, 404].includes(failure.status),
        message: 'Requirement details changed or could not be read. Use Refresh in the Spec modal.' });
    } finally { if (!controller.signal.aborted) setPaging(false); }
  }
  const planning = dimensions.map(([label, numerator, denominator, section]) => ({ label, section,
    value: ratio(data?.structure.summary?.[numerator], data?.structure.summary?.[denominator]) }));
  const applicable = planning.filter(row => row.value && row.value.total > 0);
  const planningValue = data?.structure.complete_for_scope && planning.every(row => row.value)
    ? ratio(applicable.filter(row => row.value!.covered === row.value!.total).length, applicable.length) : null;
  const progressEmpty = progress.loading ? 'Loading' : 'Unavailable';
  const requirementProgress = includeRequirements ? progress.value?.requirement_progress : undefined;
  const recordedRequirements = new Map(requirementProgress?.items.map(item => [item.ref, item]));
  const assessedRequirements = new Map((includeRequirements ? projection?.units ?? [] : [])
    .filter(row => row.card_id === null).map(row => [row.ref, row]));
  const references = projection?.page.has_more ? [...assessedRequirements.keys()]
    : [...new Set([...assessedRequirements.keys(), ...recordedRequirements.keys()])];
  const rows = references.map(ref => {
    const recorded = recordedRequirements.get(ref);
    const assessed = assessedRequirements.get(ref);
    const implementation = recorded?.implementation ?? assessed?.implementation_state ?? 'unknown';
    const verification = recorded?.verification ?? assessed?.verification_state ?? 'unknown';
    return { ref, recorded, assessed, implementation, verification,
      resolved: ['reported', 'satisfied', 'not_required'].includes(implementation)
        && ['verified', 'satisfied', 'not_required'].includes(verification) };
  }).sort((left, right) => Number(left.resolved) - Number(right.resolved));
  useEffect(() => {
    if (data || proof) performance.mark?.('pulse:coverage:useful', { detail: { specId, edition, revision: readRevision } });
  }, [data, proof, specId, edition, readRevision]);
  if (!started) return <PulseLoader label="Loading the current Spec snapshot…" size="sm" />;
  const headingId = `spec-coverage-${specId}-heading`;
  const planningFreshness = canReadSummary && <div aria-label="Planning freshness" className="text-xs">
    {state.loading && !data && <PulseLoader label="Loading coverage…" size="sm" />}
    {data && <p role="status">{state.previous ? 'Previous planning data' : 'Planning data is current'}{state.loading ? ' · Updating' : ''}</p>}
    {coverage?.mode !== 'detail' && state.error && <p role="alert" className="text-amber-700 dark:text-amber-300">{state.error}</p>}
  </div>;
  const deliveryFreshness = canReadImplementation && <div aria-label="Delivery freshness" className="text-xs">
    <p role="status">{freshness === 'current' ? 'Delivery data is current' : freshness === 'updating'
      ? `${proof ? 'Previous delivery data · ' : ''}Delivery data is updating`
      : freshness === 'pending_initial' || readiness.loading ? 'Delivery data is waiting for calculation'
        : `${proof ? 'Previous delivery data · ' : ''}Delivery calculation is unavailable`}</p>
    {readiness.error && <p role="alert">{readiness.error}</p>}
    {detail === 'implementation' && pageError && <p role="alert">{pageError.message}</p>}
  </div>;
  return <section className="space-y-5 text-sm text-gray-700 dark:text-gray-300" aria-labelledby={headingId}>
    <header>
      <h3 ref={heading} id={headingId} tabIndex={-1} className="text-lg font-semibold text-gray-900 dark:text-white">
        {detail ? detailTitles[detail] : 'Coverage'}
      </h3>
      {detail
        ? <button type="button" className={`${button} mt-3`} onClick={returnToOverview}>
          <ArrowLeft size={14} aria-hidden="true" /> Back to Coverage
        </button>
        : <>
          <p className="mt-1 text-gray-500 dark:text-gray-400">What is planned, implemented and verified.</p>
          <ContextualHelpLink sectionId="spec-coverage" className="mt-2 text-xs">How Coverage works</ContextualHelpLink>
        </>}
    </header>
    {!detail && <>
      {canReadSummary && canReadImplementation && <section aria-label="Delivery status" className="rounded-xl border border-gray-200 p-4 dark:border-gray-700">
        <h4 className="font-semibold">Delivery status</h4>
        {delivery.loading && !deliveryStatus && <PulseLoader label="Loading delivery status…" size="sm" />}
        {delivery.previous && <p role="status">Previous delivery status · {delivery.loading ? 'Updating' : 'Current status unavailable'}</p>}
        {delivery.error && <p role="alert">{delivery.error}</p>}
        {deliveryStatus && <><div className="mt-3 flex flex-wrap gap-x-6 gap-y-2">{deliveryStatus.groups.map(group =>
          <p key={group.id}>{groupLabels[group.id]}: <strong>{group.count ?? 'Unknown'}</strong></p>)}</div>
          {!deliveryStatus.complete && <p role="status" className="mt-2 text-xs">Delivery status {deliveryStatus.projection.freshness === 'updating' ? 'is updating' : 'is not yet confirmed'}.</p>}</>}
      </section>}
      <div className={`grid gap-3 ${canReadSummary && canReadImplementation ? 'sm:grid-cols-3' : canReadImplementation ? 'sm:grid-cols-2' : ''}`}>
        {canReadSummary && <Meter label={detailTitles.planning} value={planningValue}
          emptyLabel={state.loading ? 'Loading' : 'Unavailable'} description="Requirement, scenario and task links."
          onOpen={() => openDetail('planning')} />}
        {canReadImplementation && <>
          <Meter label={detailTitles.implementation} value={recordedRatio(progress.value?.implementation)}
            emptyLabel={progressEmpty} zeroLabel="No criteria" description="Criteria recorded as implemented."
            onOpen={() => openDetail('implementation')} />
          <Meter label={detailTitles.verification} value={recordedRatio(progress.value?.verified)}
            emptyLabel={progressEmpty} zeroLabel="No scenarios" description="Scenarios with current accepted evidence."
            onOpen={() => openDetail('verification')} />
        </>}
      </div>
      {(progress.previous || progress.value?.projection_current === false) && <p role="status" className="text-xs">
        {progress.loading || progress.value?.projection_current === false ? 'Updating recorded progress…' : 'Previous recorded progress'}
      </p>}
      {progress.error && <p role="alert" className="text-xs">{progress.error}</p>}
      {planningFreshness}
      {deliveryFreshness}
      <p className="text-xs text-gray-500">{edition !== undefined ? `Edition ${edition} · ` : data ? `Edition ${data.edition} · ` : ''}Informational view — this does not approve a gate. Waivers do not count as proven work.</p>
    </>}
    {detail === 'planning' && <>
      {planningFreshness}
      <section aria-label="Authoritative structural coverage" className="grid gap-3 sm:grid-cols-2">{planning.map(({ label, section, value }) =>
        <article key={label} className="rounded-xl border border-gray-200 p-4 dark:border-gray-700"><h4 className="font-medium">{label}</h4>
          <p className="my-2">{!value ? 'Unavailable' : value.total === 0 ? 'No items in scope'
            : `${value.percent}% · ${value.covered} / ${value.total} linked · ${value.total - value.covered} missing`}</p>
          {value && value.total > 0 && <CoverageBar label={label} covered={value.covered} total={value.total} />}
          <button className={button} onClick={() => onOpenSection(section)}>{value && value.covered < value.total && canCorrect.includes(section) ? `Correct ${section} links` : `Open ${section}`}</button>
        </article>)}</section>
      <details className="rounded-lg border border-gray-200 p-3 text-xs dark:border-gray-700" onToggle={event => {
        if (!event.currentTarget.open) leavePlanning();
        else if (mode.current !== 'detail') {
          mode.current = 'detail';
          void load('detail');
        }
      }}>
        <summary className="cursor-pointer">Technical diagnostics</summary>
        {projection?.projection.generation_id && <p className="mt-3 break-all">Delivery generation: {projection.projection.generation_id}</p>}
        {coverage?.mode === 'detail' && state.loading && <PulseLoader label="Loading graph details…" size="sm" />}
        {coverage?.mode === 'detail' && state.error && <div role="alert" className="mt-3">
          <p>{state.error}</p>
          <button className={button} onClick={() => void load('detail')}>Retry graph details</button>
        </div>}
        {data?.structure.graph.state === 'unavailable' && coverage?.mode === 'detail' && !state.loading && !state.error &&
          <div className="mt-3 space-y-2">
            <p role="status">The graph details could not be loaded.</p>
            <button className={button} onClick={() => void load('detail')}>Retry graph details</button>
          </div>}
        {data && !state.error && data.structure.graph.state !== 'unavailable' && coverage?.mode === 'detail' && <section aria-label="Structural graph observations" className="mt-3 space-y-2">
          <p>Graph access: {data.structure.graph.state}. Observation: {data.projection_freshness.checked_at}.</p>
          <p>Missing graph observations are not proof of missing work.</p>
          <p>Source nodes: {data.structure.graph.expected_nodes ?? 'Unknown'}. Observed nodes: {data.structure.graph.observed_nodes ?? 'Unknown'}.</p>
          <ul className="space-y-2 break-all">{data.items.map((item, index) => item.kind === 'delivery' ? null : <li key={index}>
            {item.kind === 'structure_node' ? `${item.node_type}: ${item.subject_ref}` : `${item.source_ref} → ${item.relation} → ${item.target_ref}`} — {observations[item.observation]}
            {item.kind === 'structure_relation' && <details><summary>Relation provenance</summary>{item.rule_id} · {item.layer} · {item.created_by}</details>}
          </li>)}</ul>
          {data.next_cursor && <button className={button} disabled={state.loading || Boolean(state.error)} onClick={() => void load('detail', data)}>Load more diagnostics</button>}
        </section>}
      </details>
    </>}
    {detail === 'implementation' && <>
      <ScopeProgressPanel boardId={boardId} specId={specId} revision={readRevision} itemKind="criterion" />
      {deliveryFreshness}
      {progress.error && <p role="alert" className="text-xs">{progress.error}</p>}
      {rows.length > 0 && <section aria-label="Requirement delivery matrix">
        <h4 className="mb-3 font-semibold text-gray-900 dark:text-gray-100">Implementation and verification by requirement</h4>
        {progress.loading && <p role="status" className="mb-2 text-xs">{requirementProgress ? 'Updating recorded progress…' : 'Loading recorded progress…'}</p>}
        {requirementProgress && progress.previous && !progress.loading && <p role="status" className="mb-2 text-xs">Previous recorded progress</p>}
        {!requirementProgress && freshness !== 'current' && <p className="mb-2 text-xs">Previous assessment · these rows do not confirm current delivery.</p>}
        <table className="w-full table-fixed border-separate border-spacing-0 text-left text-xs leading-relaxed max-sm:block">
          <thead className="bg-gray-100 text-gray-700 max-sm:sr-only dark:bg-gray-800 dark:text-gray-200"><tr>
            {['Requirement', 'Implementation', 'Verification', 'Impact', 'Next action'].map(label =>
              <th scope="col" key={label} className="px-3 py-2 align-top first:rounded-tl-lg last:rounded-tr-lg">
                {label}
              </th>)}</tr></thead>
          <tbody className="max-sm:block">{rows.map(row => {
            const diagnosis = row.recorded ? { reason: recordedImpact(row.recorded), next: row.recorded.next_step ?? '—' }
              : row.assessed ? impact(row.assessed) : { reason: '—', next: '—' };
            const title = requirementTitles[row.ref.slice(row.ref.indexOf(':') + 1)] ?? row.recorded?.label;
            return <tr key={row.ref}
              className="max-sm:mb-3 max-sm:block max-sm:rounded-lg max-sm:border max-sm:border-gray-200 max-sm:p-2 sm:even:bg-gray-50 dark:max-sm:border-gray-700 dark:sm:even:bg-gray-800/40">
              {[title && title.length <= 140 ? <span className="block font-medium">{title}</span> : <details>
                <summary className="cursor-pointer font-medium">{title ? `${title.slice(0, 140).trimEnd()}…` : row.ref.startsWith('card:') ? 'Task details' : 'Requirement details'}</summary>
                {title && <p className="mt-2">{title}</p>}<p className="mt-2 break-all text-gray-500">Reference: {row.ref}</p>
              </details>,
                <RequirementPhase state={row.implementation} />, <RequirementPhase state={row.verification} verification />,
                diagnosis.reason, <span className="font-medium text-gray-900 dark:text-gray-100">{diagnosis.next}</span>].map((value, index) =>
                <td key={index} className="break-words px-3 py-2.5 align-top max-sm:block sm:border-b sm:border-gray-200 dark:sm:border-gray-700">
                  <span className="mb-1 block font-semibold sm:hidden">{['Requirement', 'Implementation', 'Verification', 'Impact', 'Next action'][index]}</span>
                  {value}
                </td>)}
            </tr>;
          })}</tbody>
        </table>
      </section>}
      {projection?.page.has_more && <button type="button" className={button} disabled={paging || readiness.loading || Boolean(pageError)}
        onClick={() => void moreRequirements()}>{paging ? 'Loading requirements…' : 'Load more requirements'}</button>}
      {projection?.page.total === 0 && !rows.length && !progress.loading && <p className="text-xs">No assessed requirements in this scope.</p>}
      <section aria-label="Repository evidence" className="space-y-2">
        <h4 className="font-semibold">Repository evidence</h4>
        <DeliveryEvidenceDetails boardId={boardId} specId={specId} revision={readRevision} canManageTaskRequirements={canManageTaskRequirements}
          externalRead={{ projection: projection && freshness ? { ...projection, projection: { ...projection.projection, freshness } } : undefined,
            loading: readiness.loading, error: readiness.error || pageError?.message, onChanged: () => setLocalRevision(value => value + 1) }}
          focusExceptionId={focusExceptionId} onOpenReadinessSpec={onOpenReadinessSpec} onOpenDecisions={() => onOpenSection('decisions')}
          skipDeliveryEvidence={skipDeliveryEvidence} onSkipDeliveryEvidenceChange={onSkipDeliveryEvidenceChange} />
      </section>
    </>}
    {detail === 'verification' &&
      <ScopeProgressPanel boardId={boardId} specId={specId} revision={readRevision} itemKind="scenario" />}
  </section>;
}
