export const columns = [
  { state: 'not_started', color: 'border-t-gray-400' },
  { state: 'in_progress', color: 'border-t-amber-500' },
  { state: 'blocked', color: 'border-t-red-500' },
  { state: 'done', color: 'border-t-green-500' },
  { state: 'cancelled', color: 'border-t-gray-500' },
] as const;

export function dropAction(source: string, destination: string) {
  if (source === destination || source === 'done' && destination !== 'in_progress' || source === 'cancelled' && destination !== 'in_progress') return undefined;
  if (destination === 'in_progress') {
    if (source === 'not_started') return 'start';
    if (source === 'blocked') return 'resume';
    return 'reopen';
  }
  if (destination === 'blocked') return 'block';
  if (destination === 'done') return 'complete';
  if (destination === 'cancelled') return 'cancel';
}
