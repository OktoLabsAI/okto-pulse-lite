import { Check, X } from 'lucide-react';
import type { SpecQualitativeDimension } from '@/types';

interface SpecValidationScoreProps {
  dimension: SpecQualitativeDimension;
  label: string;
  value: number;
  threshold?: number | null;
  unavailableThresholdLabel?: string;
  direction: 'min' | 'max';
}

export function SpecValidationScore({
  dimension,
  label,
  value,
  threshold,
  unavailableThresholdLabel = 'No board threshold',
  direction,
}: SpecValidationScoreProps) {
  const passes = threshold == null
    ? null
    : direction === 'min'
      ? value >= threshold
      : value <= threshold;
  const ringTone = passes == null
    ? 'border-blue-400 text-blue-700 dark:border-blue-500 dark:text-blue-300'
    : passes
      ? 'border-emerald-400 text-emerald-700 dark:border-emerald-500 dark:text-emerald-300'
      : 'border-red-400 text-red-700 dark:border-red-500 dark:text-red-300';
  const thresholdLabel = threshold == null
    ? unavailableThresholdLabel
    : `${direction === 'min' ? 'Minimum' : 'Maximum'} ${threshold}`;
  const accessibleMetricLabel = label.toLowerCase().endsWith('score')
    ? label
    : `${label} score`;

  return (
    <div className="flex min-w-0 flex-col items-center text-center">
      <div
        role="img"
        aria-label={`${accessibleMetricLabel} ${value} out of 100, ${thresholdLabel}`}
        data-testid={`spec-validation-score-${dimension}`}
        className={`flex h-20 w-20 items-center justify-center rounded-full border-4 ${ringTone}`}
      >
        <span aria-hidden="true" className="text-2xl font-bold leading-none">
          {value}
          <span className="ml-0.5 text-sm font-semibold text-surface-400">/100</span>
        </span>
      </div>
      <p className="mt-2 text-xs font-semibold text-surface-700 dark:text-surface-200">
        {label}
      </p>
      <p className="mt-1 flex items-center gap-1 text-[10px] text-surface-500 dark:text-surface-400">
        {thresholdLabel}
        {passes === true && <Check size={11} className="text-emerald-600 dark:text-emerald-400" aria-hidden="true" />}
        {passes === false && <X size={11} className="text-red-600 dark:text-red-400" aria-hidden="true" />}
      </p>
    </div>
  );
}
