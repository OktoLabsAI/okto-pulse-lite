import { CircleCheck, CircleMinus, CircleX, Clock3, TriangleAlert } from 'lucide-react';

const tones = {
  success: { Icon: CircleCheck, color: 'bg-emerald-50 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300' },
  danger: { Icon: CircleX, color: 'bg-rose-50 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300' },
  warning: { Icon: TriangleAlert, color: 'bg-amber-50 text-amber-900 dark:bg-amber-950/60 dark:text-amber-300' },
  pending: { Icon: Clock3, color: 'bg-sky-50 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300' },
  neutral: { Icon: CircleMinus, color: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200' },
};

export type ProgressStatusTone = keyof typeof tones;

export function ProgressStatusBadge({ label, tone }: { label: string; tone: ProgressStatusTone }) {
  const { Icon, color } = tones[tone];
  return <span className={`inline-flex max-w-full items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium leading-tight ${color}`}>
    <Icon size={13} aria-hidden="true" className="shrink-0" />
    {label}
  </span>;
}
