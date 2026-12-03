import { useState } from 'react';
import { AccessiblePaginator } from '@/components/shared/AccessiblePaginator';
import { paginationPageCount } from '@/components/shared/pagination';
import { DEFAULT_PAGINATION_PAGE_SIZE, type PaginationState } from '@/hooks/usePersistedPagination';
import type { ScopeRequirementProgressItem } from '@/types/scope-progress';

const implementationLabels: Record<ScopeRequirementProgressItem['implementation'], string> = {
  pending: 'Awaiting report', partial: 'Partially reported', reported: 'Implemented · reported',
  blocked: 'Blocked', not_required: 'Not required',
};
const verificationLabels: Record<ScopeRequirementProgressItem['verification'], string> = {
  waiting: 'Awaiting implementation', pending: 'Awaiting evidence', verified: 'Verified',
  blocked: 'Blocked', failed: 'Failed', stale: 'Evidence outdated', not_required: 'Not required',
};

export function ScopeRequirementProgress({ items }: { items: ScopeRequirementProgressItem[] }) {
  const [pagination, setPagination] = useState<PaginationState>({ page: 1, pageSize: DEFAULT_PAGINATION_PAGE_SIZE });
  if (!items.length) return <p>No requirements are assigned to this Task.</p>;
  const { pageSize } = pagination;
  const page = Math.min(pagination.page, paginationPageCount(items.length, pageSize));
  const offset = (page - 1) * pageSize;

  return <div className="space-y-3">
    <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-700">
      <table aria-label="Implementation and verification by requirement" className="w-full text-left text-sm">
        <thead className="bg-gray-50 dark:bg-gray-800">
          <tr>
            <th className="p-3" scope="col">Requirement / Objective</th>
            <th className="p-3" scope="col">Implementation</th>
            <th className="p-3" scope="col">Verification</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
          {items.slice(offset, offset + pageSize).map(item => <tr key={item.ref}>
            <th className="min-w-48 break-words p-3 align-top font-medium" scope="row">{item.label}</th>
            <td className="p-3 align-top">{implementationLabels[item.implementation]}</td>
            <td className="min-w-36 p-3 align-top">
              {verificationLabels[item.verification]}
              {item.next_step && <p className="mt-1 text-xs text-gray-600 dark:text-gray-400">{item.next_step}</p>}
            </td>
          </tr>)}
        </tbody>
      </table>
    </div>
    {(items.length > DEFAULT_PAGINATION_PAGE_SIZE || pageSize !== DEFAULT_PAGINATION_PAGE_SIZE) && <AccessiblePaginator
      page={page} pageSize={pageSize} totalFiltered={items.length} totalOverall={items.length}
      onPaginationChange={({ page: nextPage, pageSize: nextPageSize }) => setPagination({ page: nextPage, pageSize: nextPageSize })}
      ariaLabel="Requirement progress pages" testId="task-requirement-progress-pages"
    />}
  </div>;
}
