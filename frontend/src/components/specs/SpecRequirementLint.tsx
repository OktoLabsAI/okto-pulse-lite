import { useState } from 'react';
import { AccessiblePaginator } from '@/components/shared/AccessiblePaginator';
import { paginationPageCount } from '@/components/shared/pagination';
import { DEFAULT_PAGINATION_PAGE_SIZE, type PaginationState } from '@/hooks/usePersistedPagination';
import type { SpecActionableLintFinding, SpecValidationWorkItem } from '@/types';

interface Props {
  findings: SpecActionableLintFinding[];
  anchorTexts?: Record<string, string>;
  onOpenItem?: (item: SpecValidationWorkItem) => (() => void) | undefined;
}

export function SpecRequirementLint({ findings, anchorTexts, onOpenItem }: Props) {
  const [pagination, setPagination] = useState<PaginationState>({ page: 1, pageSize: DEFAULT_PAGINATION_PAGE_SIZE });
  if (!findings.length) return null;

  const { pageSize } = pagination;
  const page = Math.min(pagination.page, paginationPageCount(findings.length, pageSize));
  const offset = (page - 1) * pageSize;

  return <section className="space-y-3 text-sm" aria-label="Requirement lint results">
    <p className="text-surface-700 dark:text-surface-300">Review these suggested corrections. They are optional for validation.</p>
    <ul className="space-y-2">
      {findings.slice(offset, offset + pageSize).map(finding => {
        const { source_ref: source } = finding;
        const label = anchorTexts?.[source.id];
        const open = onOpenItem?.({
          id: source.id, kind: 'repair', check: 'requirement_lint', action: 'fix_requirement_text',
          source_ref: source, source_label: label ?? null, title: finding.title, instruction: finding.remediation,
          reason_codes: [], tool: null, fields: [], required_profiles: [],
        });
        return <li key={source.id} className="space-y-2 rounded-lg border border-surface-200 p-3 dark:border-surface-700">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h4 className="font-semibold text-surface-900 dark:text-white">{finding.title}</h4>
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900 dark:bg-amber-950 dark:text-amber-300">
              Review recommended
            </span>
          </div>
          <p className="whitespace-pre-wrap break-words text-xs text-surface-600 dark:text-surface-300">{label ?? source.id}</p>
          <p>{finding.remediation}</p>
          {open && <button type="button" onClick={open}
            className="font-semibold text-violet-700 hover:underline dark:text-violet-300">
            {source.type === 'acceptance_criterion' ? 'Open criterion' : 'Open requirement'}
          </button>}
        </li>;
      })}
    </ul>
    {(findings.length > DEFAULT_PAGINATION_PAGE_SIZE || pageSize !== DEFAULT_PAGINATION_PAGE_SIZE) && <AccessiblePaginator
      page={page} pageSize={pageSize} totalFiltered={findings.length} totalOverall={findings.length}
      onPaginationChange={({ page: nextPage, pageSize: nextPageSize }) => setPagination({ page: nextPage, pageSize: nextPageSize })}
      ariaLabel="Requirement lint pages" testId="spec-requirement-lint-pages"
    />}
  </section>;
}
