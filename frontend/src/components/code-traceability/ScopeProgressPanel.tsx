import { useEffect, useId, useRef, useState } from 'react';
import { notifyReadinessChanged, READINESS_CHANGED } from '@/lib/readinessEvents';
import { useDashboardApi } from '@/services/api';
import { ProgressRing } from '@/components/shared/ProgressRing';
import type { BoardScopeProgress, ScopeProgress, ScopeProgressGate, ScopeProgressItem, ScopeProgressMetric } from '@/types/scope-progress';
import { ScopeRequirementProgress } from './ScopeRequirementProgress';
import { ScopeTaskProgressForm } from './ScopeTaskProgressForm';
import { ProgressStatusBadge, type ProgressStatusTone } from './ProgressStatusBadge';
import { isRetriableReadinessError, ReadinessContractError } from './readinessTransport';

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

const statusTones: Record<ScopeProgressItem['status'], ProgressStatusTone> = {
  done: 'success', passed: 'success', failed: 'danger', blocked: 'danger', pending: 'pending',
  not_run: 'pending', unassigned: 'warning', ambiguous: 'warning', stale: 'warning',
};

const evidenceLabels = {
  passed: { label: 'Current proof', tone: 'success' },
  failed: { label: 'Failed proof', tone: 'danger' },
  blocked: { label: 'Evidence blocked', tone: 'danger' },
  stale: { label: 'Proof needs recheck', tone: 'warning' },
  missing: { label: 'No accepted evidence', tone: 'neutral' },
} as const;

const kindLabels = { criterion: 'Criterion', scenario: 'Scenario', scope: 'Scope' };

function EvidenceStatus({ item }: { item: ScopeProgressItem }) {
  const { label, tone } = evidenceLabels[item.verification_status ?? 'missing'];
  return <div className="space-y-2">
    <p className="flex flex-wrap items-center gap-2 text-xs text-gray-600 dark:text-gray-300">
      Evidence <ProgressStatusBadge label={label} tone={tone} />
    </p>
    {item.verification_id && <details className="text-xs text-gray-600 dark:text-gray-300">
      <summary className="cursor-pointer font-medium">Evidence reference</summary>
      <code className="mt-1 block break-all rounded bg-gray-100 px-2 py-1 dark:bg-gray-800">{item.verification_id}</code>
    </details>}
  </div>;
}

const gateResults = { pass: 'Passed', fail: 'Blocked', skipped: 'Skipped' };

const gateChecks: Record<keyof ScopeProgressGate['configuration'], string> = {
  implementation_results_required: 'Implementation results',
  criterion_links_required: 'Criterion links',
  scenario_results_required: 'Scenario results',
};

function CompletionGate({ gate }: { gate: ScopeProgressGate }) {
  return <details className="rounded-lg border border-gray-200 p-3 dark:border-gray-700">
    <summary className="cursor-pointer font-medium">
      Scope completion gate · <span className={gate.result === 'fail' ? 'text-amber-700 dark:text-amber-400' : undefined}>
        {gateResults[gate.result]}
      </span>
    </summary>
    <p className="mt-2">{gate.evaluation_reason}</p>
    <dl className="mt-2 grid gap-x-4 gap-y-2 break-words text-xs sm:grid-cols-2">
      <div><dt>Gate ID</dt><dd>{gate.id}</dd></div>
      <div><dt>Origin</dt><dd>{gate.origin}</dd></div>
      <div><dt>Status</dt><dd>{gate.enabled ? 'Enabled' : 'Disabled'} · {gate.severity}</dd></div>
      <div><dt>Scope</dt><dd>{gate.scope.type} {gate.scope.id} · Revision {gate.revision}</dd></div>
      {(Object.keys(gateChecks) as (keyof typeof gateChecks)[]).map(check => <div key={check}>
        <dt>{gateChecks[check]}</dt>
        <dd>{gate.configuration[check] ? 'Required' : 'Advisory'}</dd>
      </div>)}
    </dl>
  </details>;
}

function ProgressMetric({ label, unit, value, circular }: {
  label: string; unit: string; value: ScopeProgressMetric; circular: boolean;
}) {
  const counts = `${value.completed} of ${value.total} ${unit}`;
  if (circular) {
    const percent = value.percent === 'unknown' ? null : value.percent;
    return <div className="flex min-w-0 flex-col items-center gap-2 text-center">
      <p className="text-sm font-medium text-gray-600 dark:text-gray-300">{label}</p>
      <ProgressRing label={label} percent={percent} description={counts} />
      <p className="text-xs text-gray-600 dark:text-gray-400">
        {percent === null && 'Unknown · '}{counts}
      </p>
    </div>;
  }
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

function Checkpoint({ checkpoint }: { checkpoint: NonNullable<ScopeProgress['latest_checkpoint']> }) {
  const source = checkpoint.source_state;
  const files = checkpoint.progress.impact_delta?.files ?? [];
  return <details className="rounded-lg border border-gray-200 p-3 dark:border-gray-700" open>
    <summary className="cursor-pointer font-medium">Latest checkpoint</summary>
    <p className="mt-1 text-xs">{checkpoint.actor_id} · {new Date(checkpoint.created_at).toLocaleString()}</p>
    <p className="mt-2 whitespace-pre-wrap break-words">{checkpoint.summary}</p>
    <p className="mt-2 whitespace-pre-wrap break-words"><strong>Remaining work</strong> · {checkpoint.remaining}</p>
    <p className="mt-2 break-words"><strong>Recovery</strong> · {source.workspace_state} · {source.recoverability.replace(/_/g, ' ')}
      {source.source_ref && ` · ${source.source_ref}`}{source.declared_revision && ` · ${source.declared_revision}`}</p>
    {files.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-4 break-words">
      {files.map(file => <li key={`${file.repo}:${file.path}`}><code>{file.path}</code>{file.note && ` · ${file.note}`}</li>)}
    </ul>}
  </details>;
}

function CompletionReport({ report }: { report: NonNullable<ScopeProgress['latest_completion_report']> }) {
  return <details className="rounded-lg border border-gray-200 p-3 dark:border-gray-700" open>
    <summary className="cursor-pointer font-medium">{report.source === 'move_to_done' ? 'Latest completion report' : 'Latest execution report'}</summary>
    <dl className="mt-2 grid gap-3 break-words sm:grid-cols-2">
      <div><dt className="font-medium">Completeness · {report.completeness}%</dt>
        <dd className="whitespace-pre-wrap">{report.completeness_justification}</dd></div>
      <div><dt className="font-medium">Drift · {report.drift}%</dt>
        <dd className="whitespace-pre-wrap">{report.drift_justification}</dd></div>
    </dl>
    {(report.author_id || report.created_at) && <p className="mt-2 text-xs">
      {[report.author_id, report.created_at && new Date(report.created_at).toLocaleString()].filter(Boolean).join(' · ')}
    </p>}
  </details>;
}

function ProgressItems({ items }: { items: ScopeProgressItem[] }) {
  return <ul className="mt-2 space-y-3">
    {items.map(item => <li key={`${item.kind}:${item.id}`}
      className="space-y-2 break-words rounded-lg border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-gray-900/30">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-[1_1_14rem]">
          <p className="text-xs text-gray-500 dark:text-gray-400">{kindLabels[item.kind]}</p>
          <p className="mt-0.5 font-semibold text-gray-900 dark:text-gray-100">{item.label}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ProgressStatusBadge label={statusLabels[item.status]} tone={statusTones[item.status]} />
          {item.blocking && <ProgressStatusBadge label="Blocks completion" tone="danger" />}
        </div>
      </div>
      {item.reported_status && <p className="text-xs text-gray-600 dark:text-gray-400">
        Reported {statusLabels[item.reported_status]}{item.reported_by && ` by ${item.reported_by}`}
        {item.reported_at && ` · ${new Date(item.reported_at).toLocaleString()}`}
      </p>}
      {item.summary && <p className="whitespace-pre-wrap text-sm leading-relaxed">{item.summary}</p>}
      {item.kind === 'scenario' && <EvidenceStatus item={item} />}
      {item.reason && <p className="rounded-md border-l-2 border-amber-400 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">{item.reason}</p>}
    </li>)}
  </ul>;
}

export function ScopeProgressPanel({ boardId, specId, cardId, revision, active = true, compact = false,
  showRequirements = false, canRecord = false, itemKind }: {
  boardId: string; specId?: string; cardId?: string; revision?: number | string; active?: boolean; compact?: boolean;
  showRequirements?: boolean; canRecord?: boolean; itemKind?: 'criterion' | 'scenario';
}) {
  const api = useDashboardApi();
  const heading = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [refresh, setRefresh] = useState(0);
  const identity = JSON.stringify([boardId, specId, cardId, itemKind, showRequirements]);
  const scope = JSON.stringify([identity, revision, refresh]);
  const [page, setPage] = useState<{ scope: string; cursor: string; snapshot: string }>();
  const requestedPage = page?.scope === scope ? page : undefined;
  const key = JSON.stringify([scope, requestedPage?.cursor]);
  const [result, setResult] = useState<{
    api: typeof api; identity: string; key: string; value?: ScopeProgress | BoardScopeProgress; failed?: true;
  }>();
  const [expandedSpec, setExpandedSpec] = useState<{ snapshot: string; id: string }>();
  const [draftScope, setDraftScope] = useState<ScopeProgress>();
  const sameScope = result?.api === api && result.identity === identity;
  const current = sameScope && result.key === key ? result : undefined;
  const value = current ? current.value : !requestedPage && sameScope ? result.value : undefined;

  useEffect(() => {
    const onChange = () => setRefresh(current => current + 1);
    if (active) window.addEventListener(READINESS_CHANGED, onChange);
    return () => window.removeEventListener(READINESS_CHANGED, onChange);
  }, [active]);

  useEffect(() => {
    if (!active || !specId || !cardId || requestedPage || itemKind) return;
    const controller = new AbortController();
    let previousSnapshot: string | undefined;
    let checking = false;
    const checkForUpdate = async () => {
      if (checking || controller.signal.aborted || document.visibilityState !== 'visible') return;
      checking = true;
      try {
        const summary = await api.getScopeProgress(boardId, specId, { cardId, limit: 1, summaryOnly: true }, controller.signal);
        if (summary.board_id !== boardId || summary.spec_id !== specId || summary.card_id !== cardId) {
          throw new ReadinessContractError('Progress scope changed');
        }
        if (summary.projection_current === false) return;
        const snapshot = summary.projection_id ?? summary.snapshot_id;
        if (!controller.signal.aborted && snapshot !== previousSnapshot) {
          previousSnapshot = snapshot;
          setRefresh(value => value + 1);
        }
      } catch (error) {
        if (!controller.signal.aborted && !isRetriableReadinessError(error)) setRefresh(value => value + 1);
      } finally {
        checking = false;
      }
    };
    const timer = window.setInterval(checkForUpdate, 15000);
    const updateIfVisible = () => {
      if (document.visibilityState === 'visible') void checkForUpdate();
    };
    document.addEventListener('visibilitychange', updateIfVisible);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', updateIfVisible);
    };
  }, [active, api, boardId, cardId, itemKind, specId, requestedPage]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    void Promise.resolve().then<ScopeProgress | BoardScopeProgress>(() => specId
      ? api.getScopeProgress(boardId, specId, {
        cardId, cursor: requestedPage?.cursor,
        ...(itemKind ? { itemKind } : {}),
        ...(compact ? { limit: 1 } : showRequirements ? { includeRequirements: true, limit: 100 } : {}),
      }, controller.signal)
      : api.getBoardScopeProgress(boardId, requestedPage?.cursor, controller.signal),
    ).then(response => {
      const wrongScope = 'spec_id' in response
        ? response.spec_id !== specId || response.card_id !== (cardId ?? null)
        : specId !== undefined;
      if (response.board_id !== boardId || wrongScope
        || (requestedPage && response.snapshot_id !== requestedPage.snapshot)) throw new ReadinessContractError('Progress scope changed');
      if (!controller.signal.aborted) setResult({ api, identity, key, value: response });
    }).catch(failure => {
      if (controller.signal.aborted) return;
      setResult(previous => ({
        api, identity, key, failed: true,
        value: !requestedPage && isRetriableReadinessError(failure) && previous?.api === api
          && previous.identity === identity ? previous.value : undefined,
      }));
    });
    return () => controller.abort();
  }, [active, api, boardId, cardId, compact, identity, itemKind, key, requestedPage, showRequirements, specId]);

  if (!active) return null;
  const board = value && 'specs' in value ? value : undefined;
  const subject = value && 'items' in value ? value : undefined;
  const circularMetrics = Boolean(cardId && !compact);
  const sectionTitle = itemKind === 'criterion' ? 'Implementation details'
    : itemKind === 'scenario' ? 'Verification details' : specId ? 'Recorded progress' : 'Board progress';
  const editScope = draftScope?.board_id === boardId && draftScope.spec_id === specId && draftScope.card_id === cardId
    ? subject ?? draftScope : undefined;
  if (compact && subject && !subject.latest_checkpoint && !subject.latest_completion_report
    && subject.implementation.total === 0 && subject.validation.total === 0) return null;
  const showPage = (nextPage: typeof page) => {
    headingRef.current?.focus();
    setPage(nextPage);
  };
  return <section aria-labelledby={heading} className="space-y-3 rounded-xl border border-gray-200 p-4 text-sm dark:border-gray-700">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h4 id={heading} ref={headingRef} tabIndex={-1} className="font-semibold">{sectionTitle}</h4>
      <div className="flex flex-wrap gap-2">
        {showRequirements && canRecord && !editScope && current && !current.failed && subject?.lifecycle === 'in_progress' && <button type="button"
          className="btn btn-primary text-xs" onClick={() => setDraftScope(subject)}>Record progress</button>}
        <button type="button" className="btn btn-secondary text-xs" onClick={() => setRefresh(current => current + 1)}>
          Refresh progress
        </button>
      </div>
    </div>
    {showRequirements && canRecord && cardId && editScope && <ScopeTaskProgressForm key={cardId}
      scope={{ ...editScope, card_id: cardId }} ready={Boolean(current && !current.failed && subject?.lifecycle === 'in_progress')}
      onCancel={() => setDraftScope(undefined)}
      onSaved={() => { setDraftScope(undefined); notifyReadinessChanged(); }} />}
    {value && !current && <p role="status" className="text-xs">Updating recorded progress…</p>}
    {current?.failed && <p role="status" className="text-xs">
      {value ? 'Showing the last confirmed progress. Refresh to check for updates.' : 'Progress unavailable. Refresh to check the current scope.'}
    </p>}
    {value ? <>
        {subject && !compact && !itemKind && <p className="text-xs text-gray-600 dark:text-gray-400">
          Spec revision {subject.spec_revision}{cardId && ` · Card revision ${subject.revision}`}
          {' · '}{subject.lifecycle.replace(/_/g, ' ')}
        </p>}
        {board && <p className="text-xs text-gray-600 dark:text-gray-400">
          Board revision {board.revision} · {board.total_specs} Specs in scope
        </p>}
        {!itemKind && <div className={`grid gap-3 ${subject?.verified ? 'sm:grid-cols-3' : 'sm:grid-cols-2'}`}>
          <ProgressMetric label={subject ? 'Reported implementation' : 'Implementation'} unit="criteria completed"
            value={value.implementation} circular={circularMetrics} />
          <ProgressMetric label={subject ? 'Scenario outcomes' : 'Validation'} unit="scenarios passed"
            value={value.validation} circular={circularMetrics} />
          {subject?.verified && <ProgressMetric label="Accepted scenario evidence" unit="scenarios with accepted proof"
            value={subject.verified} circular={circularMetrics} />}
        </div>}
        {subject?.latest_checkpoint && <Checkpoint checkpoint={subject.latest_checkpoint} />}
        {subject?.latest_completion_report && <CompletionReport report={subject.latest_completion_report} />}
        {!compact && !itemKind && value.blocking_count != null && value.blocking_count > 0 && <p className="text-amber-700 dark:text-amber-400">
          Blocking items {value.blocking_count}
        </p>}
        {!compact && !itemKind && subject?.completion_gate && <CompletionGate gate={subject.completion_gate} />}
        {showRequirements && <section aria-label="Requirement progress" className="space-y-2">
          <h4 className="font-semibold">Requirement progress</h4>
          {subject?.requirement_progress
            ? <ScopeRequirementProgress items={subject.requirement_progress.items} />
            : <p>The Task requirements could not be verified.</p>}
        </section>}
        {board && board.specs.length > 0 && <ul aria-label="Spec progress" className="divide-y divide-gray-200 dark:divide-gray-700">
          {board.specs.map(spec => {
            const open = expandedSpec?.snapshot === board.snapshot_id && expandedSpec.id === spec.spec_id;
            return <li key={spec.spec_id} className="space-y-2 py-2">
              <button type="button" aria-expanded={open} className="break-words text-left font-medium text-blue-700 dark:text-blue-300"
                onClick={() => setExpandedSpec(open ? undefined : { snapshot: board.snapshot_id, id: spec.spec_id })}>
                {spec.title}
              </button>
              <p className="text-xs text-gray-600 dark:text-gray-400">
                Revision {spec.spec_revision} · {spec.lifecycle.replace(/_/g, ' ')} · {spec.pending_count} pending · {spec.blocking_count} blocking
              </p>
              {open && <ScopeProgressPanel boardId={boardId} specId={spec.spec_id} revision={spec.spec_revision} />}
            </li>;
          })}
        </ul>}
        {itemKind && subject && (subject.items.length ? <ProgressItems items={subject.items} />
          : <p className="text-xs text-gray-500 dark:text-gray-400">
            {itemKind === 'criterion' ? 'No criteria in this Spec.' : 'No scenarios in this Spec.'}
          </p>)}
        {!itemKind && !compact && subject && subject.items.length > 0 && <details open={requestedPage ? true : undefined}>
          <summary className="cursor-pointer text-sm font-medium">Criteria and scenarios</summary>
          <ProgressItems items={subject.items} />
        </details>}
        {current && !current.failed && !compact && (requestedPage || value.next_cursor) && <div className="flex flex-wrap gap-2">
          {requestedPage && <button type="button" className="btn btn-secondary text-xs" onClick={() => showPage(undefined)}>
            {board ? 'First Specs' : 'First items'}
          </button>}
          {value.next_cursor && <button type="button" className="btn btn-secondary text-xs"
            onClick={() => showPage({ scope, cursor: value.next_cursor!, snapshot: value.snapshot_id })}>
            {board ? 'Next Specs' : 'Next items'}
          </button>}
        </div>}
      </> : !current?.failed && <p role="status">Loading progress…</p>}
  </section>;
}
