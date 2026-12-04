import type { SpecStatus } from '@/types';

const VALIDATION_STAGE_STATUSES: ReadonlySet<SpecStatus> = new Set([
  'draft',
  'review',
  'approved',
  'validated',
  'in_progress',
  'done',
]);

export function canSubmitFromSpecStatus(status: SpecStatus): boolean {
  return status === 'draft' || status === 'review' || status === 'approved';
}

export function isSpecValidationAvailable(status: SpecStatus): boolean {
  return VALIDATION_STAGE_STATUSES.has(status);
}
