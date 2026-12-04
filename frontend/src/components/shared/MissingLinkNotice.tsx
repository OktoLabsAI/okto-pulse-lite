import type { MissingLinkContext } from '@/types';

export function MissingLinkNotice({ context, scope }: {
  context?: MissingLinkContext | null;
  scope: { type: 'spec' | 'card'; id: string; revision?: number };
}) {
  if (!context || context.status === 'not_authorized') return null;
  if (!context.mode || context.would_block_done == null) {
    return <p role="status" className="text-xs text-amber-700 dark:text-amber-300">
      Current reference checks are unavailable.
    </p>;
  }
  const blocking = context.mode === 'blocking';
  const unavailable = context.status === 'unavailable';
  const hasFindings = !unavailable && Boolean(context.finding_count);
  const result = context.would_block_done ? 'Blocked' : blocking ? 'Passed' : 'Skipped';
  const borderColor = unavailable || hasFindings ? 'border-amber-300 dark:border-amber-700' : 'border-gray-200 dark:border-gray-700';
  return <section aria-label="Missing reference checks" className={`mb-3 rounded border ${borderColor} p-3 text-sm`}>
    <p className="font-medium">Reference gate · {result}</p>
    {unavailable ? <p role="status">
      Current reference checks are unavailable.
      {blocking && ' Completion requires a successful check. Retry after the source is available.'}
    </p> : hasFindings ? <>
      <p>{context.finding_count} unresolved declared reference(s)</p>
      <p>{blocking ? 'Correct these references before completion.' : 'Advisory: these references do not block completion.'}</p>
    </> : <p>Current declared references are resolved.</p>}
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer">Gate details</summary>
      <dl className="mt-1 grid gap-x-3 gap-y-1 break-words sm:grid-cols-2">
        <div><dt>Gate ID</dt><dd>{scope.type}.done.missing_link_gate</dd></div>
        <div><dt>Origin</dt><dd>{context.authority}</dd></div>
        <div><dt>Status</dt><dd>{blocking ? 'Enabled · Blocking' : 'Disabled · Advisory'}</dd></div>
        <div><dt>Scope</dt><dd>{scope.type} {scope.id}{scope.revision !== undefined && ` · Revision ${scope.revision}`}</dd></div>
      </dl>
    </details>
    {hasFindings && <ul className="mt-2 space-y-2">
      {context.findings.map((finding) => <li key={`${finding.source_ref}:${finding.field}:${finding.target_ref}`}>
        <p>{finding.reason === 'target_ambiguous' ? 'The target ID is ambiguous.' : 'The target is absent from the permitted scope.'}</p>
        <p className="break-all text-xs">Source: {finding.source_ref} · Field: {finding.field}</p>
        <p className="break-all text-xs">Reference: {finding.target_ref}</p>
        <p className="text-xs">{finding.correction_operation === 'update_card'
          ? 'Review this Card’s declared links.' : 'Review the declared links in the Spec. If locked, use the authorized revision workflow.'}</p>
      </li>)}
    </ul>}
    {context.truncated && <p className="mt-2 text-xs">Showing a bounded selection. Review the remaining declared links in this artifact.</p>}
  </section>;
}
