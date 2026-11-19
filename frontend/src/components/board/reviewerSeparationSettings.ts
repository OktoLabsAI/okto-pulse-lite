export const REVIEWER_SEPARATION_MODES = ['off', 'warn'] as const;

export function normalizeReviewerSeparationMode(
  value: unknown,
): (typeof REVIEWER_SEPARATION_MODES)[number] | null {
  if (value === undefined || value === 'enforce') return 'warn';
  return value === 'off' || value === 'warn' ? value : null;
}
