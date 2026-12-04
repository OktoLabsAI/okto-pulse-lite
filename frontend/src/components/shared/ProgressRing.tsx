import type { CSSProperties } from 'react';

interface ProgressRingProps {
  label: string;
  percent: number | null;
  counts?: { completed: number; total: number };
  description?: string;
}

export function ProgressRing({ label, percent, counts, description }: ProgressRingProps) {
  const known = percent !== null;
  // Sweep from red through amber to emerald as the amount completed increases.
  const color = known ? { '--progress-hue': 1.5 * percent } as CSSProperties : undefined;

  return (
    <div
      role={known ? 'progressbar' : undefined}
      aria-label={known ? label : undefined}
      aria-valuemin={known ? 0 : undefined}
      aria-valuemax={known ? counts?.total ?? 100 : undefined}
      aria-valuenow={known ? counts?.completed ?? percent : undefined}
      aria-valuetext={known ? [`${percent}%`, description].filter(Boolean).join(', ') : undefined}
      aria-hidden={known ? undefined : true}
      style={color}
      className="relative grid h-20 w-20 shrink-0 place-items-center rounded-full"
    >
      <svg viewBox="0 0 80 80" aria-hidden="true" className="absolute inset-0 h-full w-full -rotate-90">
        <circle cx="40" cy="40" r="38" fill="none" strokeWidth="4"
          className={known ? 'stroke-[hsl(var(--progress-hue)_65%_50%/0.25)]' : 'stroke-surface-200 dark:stroke-surface-700'} />
        {known && percent > 0 && <circle cx="40" cy="40" r="38" fill="none" strokeWidth="4"
          pathLength="100" strokeDasharray={`${percent} 100`}
          className="stroke-[hsl(var(--progress-hue)_65%_46%)] dark:stroke-[hsl(var(--progress-hue)_70%_56%)]" />}
      </svg>
      <span aria-hidden="true" className={`text-2xl font-bold tabular-nums leading-none ${known
        ? 'text-[hsl(var(--progress-hue)_75%_29%)] dark:text-[hsl(var(--progress-hue)_80%_75%)]'
        : 'text-surface-500 dark:text-surface-400'}`}>
        {known ? `${percent}%` : '—'}
      </span>
    </div>
  );
}
