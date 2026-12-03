/**
 * KanbanCard - Individual card component
 */

import { useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { format } from 'date-fns';
import { enUS } from 'date-fns/locale';
import { Bug, FlaskConical, Calendar, GripVertical, FileText, AlertCircle, Check, ShieldCheck, ShieldX } from 'lucide-react';
import type { CardSummary } from '@/types';
import type { CardScopeProgress, ScopeProgressMetric } from '@/types/scope-progress';
import { PRIORITY_COLORS, PRIORITY_LABELS, BUG_SEVERITY_LABELS, BUG_SEVERITY_COLORS } from '@/types';
import type { KGCognitivePendingBadgeView } from '@/services/kg-health-api';
import { CognitivePendingBadge } from '@/components/knowledge/CognitivePendingBadge';
import { QABadge } from '@/components/shared/QABadge';
import { DeliveryReadinessView, type DeliveryReadinessState } from '@/components/code-traceability/DeliveryReadinessView';
import { useDashboardStore } from '@/store/dashboard';

interface KanbanCardProps {
  deliveryReadiness?: DeliveryReadinessState;
  progress?: CardScopeProgress;
  card: CardSummary;
  onClick: (cardId: string) => void;
  nameMap: Record<string, string>;
  canDrag?: boolean;
  /** KG-03.6 — read-only cognitive consolidation badge. Resolved at
   * the KanbanBoard level in one batch HTTP request; the card just
   * renders whatever the parent passes. */
  cognitiveBadge?: KGCognitivePendingBadgeView;
}

function displayName(id: string, nameMap: Record<string, string>): string {
  if (nameMap[id]) return nameMap[id];
  if (id.startsWith('user_')) return 'User';
  return id.slice(0, 8);
}

function validationFailed(validation: NonNullable<CardSummary['validations']>[number]): boolean {
  return validation.outcome === 'failed';
}

function validationPassed(validation: NonNullable<CardSummary['validations']>[number]): boolean {
  return validation.outcome === 'success';
}

function CardProgressRing({ phase, metric }: { phase: 'Implementation' | 'Verification'; metric?: ScopeProgressMetric }) {
  const percent = typeof metric?.percent === 'number' ? metric.percent : undefined;
  const unit = phase === 'Implementation' ? 'criteria completed' : 'scenarios verified';
  const explanation = metric?.total ? `${metric.completed} of ${metric.total} ${unit}` : undefined;
  const value = percent === undefined ? '—' : `${percent}%`;
  const progressProps = percent === undefined ? {} : {
    role: 'progressbar', 'aria-label': phase, 'aria-valuemin': 0, 'aria-valuemax': 100,
    'aria-valuenow': percent, 'aria-valuetext': explanation ? `${value}, ${explanation}` : value,
  };
  return <div className="flex min-w-0 flex-col items-center gap-1 text-center" title={explanation}>
    <span className="text-[11px] font-medium text-gray-600 dark:text-gray-300">{phase}</span>
    <div className="relative grid size-[3.25rem] place-items-center" {...progressProps}>
      <span aria-hidden="true"
        className={`absolute inset-0 rounded-full bg-gray-200 dark:bg-gray-700 ${phase === 'Implementation' ? 'text-sky-500' : 'text-emerald-500'}`}
        style={{
          backgroundImage: `conic-gradient(currentColor ${percent ?? 0}%, transparent 0)`,
          maskImage: 'radial-gradient(farthest-side, transparent calc(100% - 5px), #000 calc(100% - 4px))',
        }} />
      <span aria-hidden="true" className="text-xs font-semibold tabular-nums text-gray-900 dark:text-gray-100">{value}</span>
      {percent === undefined && <span className="sr-only">Percentage unavailable</span>}
    </div>
  </div>;
}

export function KanbanCard({ card, onClick, nameMap, canDrag = true, cognitiveBadge, deliveryReadiness, progress }: KanbanCardProps) {
  const openCardModal = useDashboardStore(state => state.openCardModal);
  const canMove = canDrag && !card.archived;
  const {
    attributes,
    listeners,
    setActivatorNodeRef,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: card.id, disabled: !canMove });

  const isBug = card.card_type === 'bug';
  const isTest = card.card_type === 'test';
  const isInValidation = card.status === 'validation';
  const isRejected = card.status === 'rejected' && !isTest;
  const validations = card.validations ?? [];
  const rejectedAttemptNumber = validations.filter(validationFailed).length || null;
  const hasPassed = card.status === 'done'
    && validations.some(validationPassed);
  const passedEntry = hasPassed
    ? [...validations].reverse().find(validationPassed)
    : null;

  const priorityColor = card.priority && card.priority !== 'none'
    ? PRIORITY_COLORS[card.priority]?.borderColor
    : '';

  const style: React.CSSProperties = {
    transform: CSS.Transform.toString(transform),
    transition,
    ...(priorityColor && !isBug && !isTest && !isInValidation ? { borderRight: `4px solid ${priorityColor}` } : {}),
    ...(isBug ? { borderLeft: '4px solid #ef4444' } : {}),
    ...(isTest ? { borderLeft: '4px solid #8b5cf6' } : {}),
    ...(isInValidation && !isBug && !isTest ? { borderLeft: '4px solid #8b5cf6' } : {}),
    ...(isRejected && !isBug ? { borderLeft: '4px solid #e11d48' } : {}),
  };

  const formattedDueDate = card.due_date
    ? format(new Date(card.due_date), 'dd MMM', { locale: enUS })
    : null;

  const isOverdue =
    card.due_date && new Date(card.due_date) < new Date() && card.status !== 'done';

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={`kanban-card ${isDragging ? 'dragging' : ''} ${isBug ? 'border-red-300 dark:border-red-500/40' : ''} ${isTest ? 'border-purple-300 dark:border-purple-500/40' : ''} ${isInValidation && !isBug && !isTest ? 'border-violet-300 dark:border-violet-500/40' : ''} ${isRejected ? 'ring-1 ring-rose-300/70 dark:ring-rose-700/70' : ''} ${card.archived ? 'opacity-50' : ''}`}
    >
      <div className="flex items-start gap-2">
        <button
          ref={setActivatorNodeRef}
          type="button"
          {...attributes}
          {...listeners}
          disabled={!canMove}
          aria-label={`Move ${card.title}`}
          className={`mt-0.5 py-2 px-1 -ml-1 text-gray-400 rounded self-stretch flex items-center ${
            canMove
              ? 'cursor-grab hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-600'
              : 'cursor-not-allowed opacity-30'
          }`}
          title={canMove ? 'Move card' : 'You cannot move this card in its current state'}
        >
          <GripVertical size={14} />
        </button>
        <div className="flex-1 min-w-0 cursor-pointer" onClick={() => onClick(card.id)}>
          <div className="flex items-center gap-1.5">
            {isBug && (
              <span className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300 uppercase tracking-wide">
                <Bug size={10} />
                bug
              </span>
            )}
            {isTest && (
              <span className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300 uppercase tracking-wide">
                <FlaskConical size={10} />
                test
              </span>
            )}
            {isInValidation && (
              <span className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300 uppercase tracking-wide">
                <ShieldCheck size={10} />
                validation
              </span>
            )}
            {isRejected && (
              <span
                className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300 uppercase tracking-wide"
                aria-label="Rejected: rework required"
                title="Rejected — move to In Progress before starting a new execution attempt"
              >
                <ShieldX size={10} />
                rejected
              </span>
            )}
            {hasPassed && (
              <span className="shrink-0 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300 uppercase tracking-wide">
                <ShieldCheck size={10} />
                validated
              </span>
            )}
            <h4 aria-label={card.title} className="min-w-0 font-medium text-sm text-gray-900 dark:text-gray-100">
              <button
                type="button"
                aria-haspopup="dialog"
                onClick={(event) => {
                  event.stopPropagation();
                  onClick(card.id);
                }}
                className="block max-w-full truncate rounded-sm text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-500"
              >
                {card.title}
              </button>
            </h4>
            <CognitivePendingBadge badge={cognitiveBadge} compact />
            <QABadge count={card.open_qa_count} compact />
            {card.spec_id && (
              <span
                className="shrink-0 inline-flex items-center gap-0.5 px-1 py-0.5 rounded text-[10px] font-medium bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300"
                title="Linked to a spec"
              >
                <FileText size={10} />
                spec
              </span>
            )}
            {card.archived && (
              <span className="shrink-0 text-[10px] px-1.5 py-0.5 rounded bg-gray-200 text-gray-500 dark:bg-gray-700 dark:text-gray-400 font-medium">archived</span>
            )}
          </div>

          {card.description && (
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 line-clamp-2">
              {card.description}
            </p>
          )}

          {/* Priority/Severity badge + Labels */}
          {(card.priority && card.priority !== 'none') || (card.labels && card.labels.length > 0) || (isBug && card.severity) ? (
            <div className="flex flex-wrap gap-1 mt-2">
              {isBug && card.severity && (
                <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${BUG_SEVERITY_COLORS[card.severity].badge} ${BUG_SEVERITY_COLORS[card.severity].dark_badge}`}>
                  {BUG_SEVERITY_LABELS[card.severity]}
                </span>
              )}
              {!isBug && card.priority && card.priority !== 'none' && (
                <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${PRIORITY_COLORS[card.priority].badge} ${PRIORITY_COLORS[card.priority].dark_badge}`}>
                  {PRIORITY_LABELS[card.priority]}
                </span>
              )}
              {card.labels?.map((label, idx) => (
                <span
                  key={idx}
                  className="text-xs px-1.5 py-0.5 rounded bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300"
                >
                  {label}
                </span>
              ))}
            </div>
          ) : null}

          {progress ? <section aria-label="Delivery progress" className={`mt-3 grid gap-2 ${isTest ? '' : 'grid-cols-2'}`}>
            {!isTest && <CardProgressRing phase="Implementation" metric={progress.implementation} />}
            <CardProgressRing phase="Verification" metric={progress.verification} />
          </section> : deliveryReadiness && <DeliveryReadinessView {...deliveryReadiness} compact
            onInspect={() => openCardModal(card.id, { tab: 'delivery', focusDiagnosis: true })} />}
          {/* Test card: scenario count */}
          {isTest && card.test_scenario_ids && card.test_scenario_ids.length > 0 && (
            <div className="flex gap-1 mt-1.5">
              <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300 inline-flex items-center gap-0.5">
                <FlaskConical size={9} />
                {card.test_scenario_ids.length} scenario{card.test_scenario_ids.length > 1 ? 's' : ''} linked
              </span>
            </div>
          )}

          {/* Bug: test task indicator */}
          {isBug && (
            <div className="flex gap-1 mt-1.5">
              {(card.linked_test_task_ids?.length ?? 0) > 0 ? (
                <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300 inline-flex items-center gap-0.5">
                  <Check size={9} />
                  {card.linked_test_task_ids!.length} test task linked
                </span>
              ) : (
                <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300 inline-flex items-center gap-0.5">
                  <AlertCircle size={9} />
                  No test task — blocked from in_progress
                </span>
              )}
            </div>
          )}

          {/* Validation detail badges */}
          {isRejected && (
            <div className="flex gap-1 mt-1.5">
              <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300 inline-flex items-center gap-0.5">
                <ShieldX size={9} />
                {rejectedAttemptNumber == null
                  ? 'Rework required'
                  : `Attempt ${rejectedAttemptNumber} rejected · rework required`}
              </span>
            </div>
          )}
          {hasPassed && passedEntry && (
            <div className="flex gap-1 mt-1.5 flex-wrap">
              <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300" title={`Confidence: ${passedEntry.confidence}%`}>
                Conf: {passedEntry.confidence}%
              </span>
              <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300" title={`Completeness: ${passedEntry.estimated_completeness}%`}>
                Compl: {passedEntry.estimated_completeness}%
              </span>
              <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300" title={`Drift: ${passedEntry.estimated_drift}%`}>
                Drift: {passedEntry.estimated_drift}%
              </span>
            </div>
          )}

          {/* Completeness & Drift badges for done cards */}
          {card.conclusions && card.conclusions.length > 0 && (() => {
            const last = card.conclusions[card.conclusions.length - 1];
            const cPct = last.completeness ?? 100;
            const dPct = last.drift ?? 0;
            const cColor = cPct >= 90 ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
              : cPct >= 70 ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300'
              : cPct >= 50 ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
              : 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300';
            const dColor = dPct <= 10 ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
              : dPct <= 25 ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300'
              : dPct <= 50 ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
              : 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300';
            return (
              <div className="flex gap-1 mt-1.5">
                <span className={`text-[9px] px-1.5 py-0.5 rounded font-medium ${cColor}`} title={`Executor-reported completeness: ${cPct}%. Delivery verification is separate.`}>
                  Execution report: {cPct}%
                </span>
                <span className={`text-[9px] px-1.5 py-0.5 rounded font-medium ${dColor}`} title={`Drift: ${dPct}%`}>
                  {dPct}% drift
                </span>
              </div>
            );
          })()}

          {/* Footer: people badges + due date */}
          <div className="flex items-center justify-between mt-2 text-xs">
            {/* People badges — distinct for Creator vs Assignee */}
            <div className="flex items-center gap-1 flex-wrap">
              {card.created_by && (
                <span
                  className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-gray-200 text-gray-600 dark:bg-gray-600 dark:text-gray-300 text-[10px] font-medium"
                  title={`Creator: ${card.created_by}`}
                >
                  C: {displayName(card.created_by, nameMap)}
                </span>
              )}
              {card.assignee_id && (
                <span
                  className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300 text-[10px] font-medium"
                  title={`Assignee: ${card.assignee_id}`}
                >
                  A: {displayName(card.assignee_id, nameMap)}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {formattedDueDate && (
                <span
                  className={`flex items-center gap-1 ${
                    isOverdue ? 'text-red-500' : 'text-gray-400'
                  }`}
                >
                  <Calendar size={12} />
                  {formattedDueDate}
                </span>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
