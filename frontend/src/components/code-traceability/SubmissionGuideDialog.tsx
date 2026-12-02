import { AlertTriangle, BookOpenCheck, Clipboard, ShieldCheck, X } from 'lucide-react';
import { useState } from 'react';
import toast from 'react-hot-toast';
import { useDialogFocusTrap } from '@/hooks/useDialogFocusTrap';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';

interface Props {
  boardId: string;
  subjectType: 'refinement' | 'card';
  subjectId: string;
  subjectVersion: number;
  onClose: () => void;
}

function agentWorkflow({
  boardId,
  subjectType,
  subjectId,
  subjectVersion,
}: Omit<Props, 'onClose'>) {
  const subjectReference = `${subjectType}:${subjectId}@${subjectVersion}`;
  const scope = JSON.stringify({
    board_id: boardId, target_type: subjectType === 'refinement' ? 'refinement' : 'task', target_id: subjectId,
  });
  const detailScope = JSON.stringify(subjectType === 'refinement'
    ? { board_id: boardId, target_type: 'refinement', target_id: subjectId, profile: 'context', context: { profile: 'summary' } }
    : { board_id: boardId, target_type: 'card', target_id: subjectId, profile: 'detail' });
  const guide = subjectType === 'refinement' ? 'discovery' : 'execution';
  const traceabilitySteps = resultSteps(subjectType);

  return [
    `Pulse Lite workflow for ${subjectReference}`,
    '',
    `1. Call pulse_next(${scope}) for current work and blockers. Use pulse_read(${detailScope}) to inspect the subject and read pulse-lite://guides/${guide} when relevant.`,
    '2. Check what source and deterministic tests are available in your own environment. Pulse Lite stores and projects the records you submit.',
    '3. For optional native Code Traceability records, use the local OpenAPI documentation at /docs. The REST paths below are relative to /api/v1/boards/{board_id}. Use your assigned agent key where the operation admits an agent.',
    ...traceabilitySteps.map((step) => step.body),
    '',
    'If you choose to attach provenance, start at POST /code-investigations and submit the observed state at POST /code-investigations/{request_id}/receipts. Include only checks actually performed. Reuse the exact payload and idempotency key on retry. Refetch the current subject after revision or source drift.',
    '',
    'Follow the effective Board policy for deterministic gates and blockers. Formal receipts are optional for the Lite workflow.',
  ].join('\n');
}

function resultSteps(subjectType: Props['subjectType']) {
  if (subjectType === 'refinement') {
    return [
      {
        title: '3 · Technical Evidence',
        body: 'For optional Code Evidence, use POST /code-evidence and GET /code-evidence/{evidence_id}. Each submission carries accepted source provenance, a normalized relative path, a narrow selector and the required content digest.',
      },
      {
        title: '4 · Normative links',
        body: 'Use POST /specs/{spec_id}/code-evidence-links to link applicable Evidence to the specific requirement, decision, contract or scenario. Record a reasoned disposition with PUT /specs/{spec_id}/code-evidence/{evidence_id}/disposition when inherited Evidence is out of scope.',
      },
    ];
  }
  return [
      {
        title: '3 · Technical anchors',
      body: 'When the Board uses technical anchors, inspect GET /implementation-targets or create one with POST /cards/{card_id}/implementation-targets. Read GET /cards/{card_id}/implementation-overlaps and resolve blockers for the current target resolutions.',
    },
    {
      title: '4 · Execution evidence',
      body: 'Read pulse-lite://guides/progress and use pulse_report_progress for criterion results and current scenario validation. Use the returned snapshot to check blockers before changing state.',
    },
  ];
}

export function SubmissionGuideDialog(props: Props) {
  const { boardId, subjectType, subjectId, subjectVersion, onClose } = props;
  const [copyUnavailable, setCopyUnavailable] = useState(false);
  const focusTrap = useDialogFocusTrap(true, '[data-submission-guide-initial-focus]');
  const subjectLabel = subjectType === 'refinement' ? 'refinement' : 'task';
  const workflow = agentWorkflow({ boardId, subjectType, subjectId, subjectVersion });
  const traceabilitySteps = resultSteps(subjectType);

  useEscapeToClose(onClose, { enabled: true, priority: 90 });

  const copyWorkflow = async () => {
    try {
      await navigator.clipboard.writeText(workflow);
      setCopyUnavailable(false);
      toast.success('Agent workflow copied');
    } catch {
      setCopyUnavailable(true);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[85] flex items-center justify-center bg-black/60 p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={focusTrap.dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="submission-guide-title"
        tabIndex={-1}
        onKeyDown={focusTrap.onKeyDown}
        className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl dark:bg-gray-800"
      >
        <header className="flex items-start justify-between gap-3 border-b border-gray-200 px-5 py-4 dark:border-gray-700">
          <div className="min-w-0">
            <h2 id="submission-guide-title" className="flex items-center gap-2 text-base font-semibold text-gray-900 dark:text-white">
              <BookOpenCheck size={18} className="text-blue-500" /> Submission guide
            </h2>
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              Hand this workflow to an authenticated external agent for the current {subjectLabel}.
            </p>
          </div>
          <button
            data-submission-guide-initial-focus
            type="button"
            onClick={onClose}
            aria-label="Close submission guide"
            className="rounded-md p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-700 dark:hover:bg-gray-700 dark:hover:text-gray-200"
          >
            <X size={18} />
          </button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          <div className="flex items-start gap-2 rounded-lg border border-blue-200 bg-blue-50/60 px-3 py-2.5 text-xs leading-5 text-blue-800 dark:border-blue-900 dark:bg-blue-950/30 dark:text-blue-300" role="note">
            <ShieldCheck size={15} className="mt-0.5 shrink-0" />
            <p>
              No source check runs from this dialog. The agent checks its own access and can submit observations for Pulse Lite to validate and display.
            </p>
          </div>

          <ol className="space-y-3 text-xs leading-5 text-gray-600 dark:text-gray-300">
            <li className="rounded-md border border-gray-200 px-3 py-2.5 dark:border-gray-700">
              <span className="font-semibold text-gray-800 dark:text-gray-100">1 · Capability check</span>
              <p className="mt-0.5">The agent determines whether its own execution environment can inspect the relevant source.</p>
            </li>
            <li className="rounded-md border border-gray-200 px-3 py-2.5 dark:border-gray-700">
              <span className="font-semibold text-gray-800 dark:text-gray-100">2 · Scoped preflight</span>
              <p className="mt-0.5">Read the current revision, Board policy and blockers with pulse_read and pulse_next.</p>
            </li>
            <li className="rounded-md border border-gray-200 px-3 py-2.5 dark:border-gray-700">
              <span className="font-semibold text-gray-800 dark:text-gray-100">Optional source provenance</span>
              <p className="mt-0.5">Native REST retains investigation and receipt records. See /docs for their scope and input requirements.</p>
            </li>
            {traceabilitySteps.map((step) => (
              <li key={step.title} className="rounded-md border border-gray-200 px-3 py-2.5 dark:border-gray-700">
                <span className="font-semibold text-gray-800 dark:text-gray-100">{step.title}</span>
                <p className="mt-0.5">{step.body}</p>
              </li>
            ))}
          </ol>

          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2.5 text-xs leading-5 text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200" role="note">
            <AlertTriangle size={15} className="mt-0.5 shrink-0" />
            <p>
              <strong>Check the Board policy.</strong> Advisory findings stay visible. Resolve any blocking findings before changing state. Refresh the subject and source revision before submitting optional evidence after a change.
            </p>
          </div>

          <div className="rounded-lg border border-gray-200 bg-gray-50/70 p-3 dark:border-gray-700 dark:bg-gray-900/40">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Context reference</p>
            <code className="mt-1 block break-all text-xs text-gray-700 dark:text-gray-200">
              {subjectType}:{subjectId}@{subjectVersion}
            </code>
          </div>
        </div>

        {copyUnavailable && (
          <div className="space-y-2 border-t border-gray-200 px-5 pt-3 text-xs dark:border-gray-700">
            <p role="alert" className="text-amber-800 dark:text-amber-300">
              Clipboard unavailable. Copy the workflow from the field below.
            </p>
            <label className="block space-y-1 text-gray-700 dark:text-gray-200">
              <span>Agent workflow</span>
              <textarea
                value={workflow}
                readOnly
                rows={3}
                onFocus={(event) => event.currentTarget.select()}
                className="input w-full resize-none font-mono text-xs"
              />
            </label>
          </div>
        )}
        <footer className="flex justify-end gap-2 border-t border-gray-200 px-5 py-3 dark:border-gray-700">
          <button type="button" onClick={onClose} className="btn btn-secondary text-xs">
            Close
          </button>
          <button
            type="button"
            onClick={() => void copyWorkflow()}
            className="btn btn-primary inline-flex items-center gap-1.5 text-xs"
          >
            <Clipboard size={13} /> Copy agent workflow
          </button>
        </footer>
      </div>
    </div>
  );
}
