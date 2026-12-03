import type { SpecQualitativeDimension, SpecQualitativeReview } from '@/types';
import { SpecValidationScore } from './SpecValidationScore';

const dimensions: Record<SpecQualitativeDimension, { label: string; prompt: string }> = {
  confidence: { label: 'Confidence', prompt: 'How strong is the evidence for this assessment?' },
  clarity: { label: 'Clarity', prompt: 'Is the expected behavior easy to understand?' },
  assertiveness: { label: 'Assertiveness', prompt: 'Are commitments explicit and testable?' },
  decidability: { label: 'Decidability', prompt: 'Can an implementer make the necessary choices from the Spec?' },
  completeness: { label: 'Planning completeness', prompt: 'Do the Tasks and scenarios cover the promised behavior?' },
  ambiguity: { label: 'Ambiguity', prompt: 'What room remains for conflicting interpretations? Lower is better.' },
};

export const qualitativeDimensions = Object.keys(dimensions) as SpecQualitativeDimension[];
export type QualitativeDraft = Partial<Record<SpecQualitativeDimension, { score: string; justification: string }>>;

export function QualitativeAssessmentFields({
  review, draft, disabled, onChange,
}: {
  review: SpecQualitativeReview;
  draft: QualitativeDraft;
  disabled: boolean;
  onChange: (draft: QualitativeDraft) => void;
}) {
  return <section className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700" aria-label="Qualitative assessment">
    <h3 className="text-sm font-semibold">Qualitative assessment</h3>
    <p className="text-xs text-gray-600 dark:text-gray-300">Give each dimension a score from 0 to 100 and cite evidence from the Spec or plan.</p>
    <div className="grid gap-3 lg:grid-cols-2">
      {qualitativeDimensions.map(key => {
        const { label, prompt } = dimensions[key];
        const value = draft[key] ?? { score: '', justification: '' };
        const update = (patch: Partial<typeof value>) => onChange({ ...draft, [key]: { ...value, ...patch } });
        return <fieldset key={key} className="space-y-2 rounded-md border border-gray-200 p-3 text-xs dark:border-gray-700" disabled={disabled}>
          <legend className="px-1 font-semibold">{label}</legend>
          <p>{prompt}</p>
          <label className="flex items-center gap-2">
            <span>Score ({key === 'ambiguity' ? 'maximum' : 'minimum'} {review.thresholds[key]})</span>
            <input aria-label={`${label} assessment score`} className="input w-20" type="number" min={0} max={100} step={1}
              value={value.score} onChange={event => update({ score: event.target.value })} />
          </label>
          <label className="grid gap-1">
            Justification
            <textarea aria-label={`${label} assessment justification`} className="input" rows={2}
              maxLength={600} value={value.justification} onChange={event => update({ justification: event.target.value })} />
          </label>
        </fieldset>;
      })}
    </div>
  </section>;
}

export function RecordedQualitativeAssessment({ review }: { review: SpecQualitativeReview }) {
  const scores = review.dimensions;
  if (!scores) return null;
  const title = review.current ? 'Recorded qualitative assessment' : 'Previous qualitative assessment';
  const tone = !review.current
    ? 'border-surface-200 bg-surface-50/70 dark:border-surface-700 dark:bg-surface-800/40'
    : review.failing_dimensions.length > 0
      ? 'border-red-300 bg-red-50/60 dark:border-red-800 dark:bg-red-950/20'
      : 'border-emerald-300 bg-emerald-50/60 dark:border-emerald-800 dark:bg-emerald-950/20';

  return (
    <section className={`rounded-xl border p-4 ${tone}`} aria-label={title}>
      <h3 className="font-semibold text-surface-900 dark:text-white">{title}</h3>
      <div className="my-4 grid grid-cols-2 gap-5 sm:grid-cols-3 xl:grid-cols-6">
        {qualitativeDimensions.map(key => (
          <SpecValidationScore
            key={key}
            dimension={key}
            label={dimensions[key].label}
            value={scores[key].score}
            threshold={review.current ? review.thresholds[key] : undefined}
            unavailableThresholdLabel="Threshold at assessment unavailable"
            direction={key === 'ambiguity' ? 'max' : 'min'}
          />
        ))}
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-3 border-t border-surface-200 pt-3 text-xs text-surface-700 dark:border-surface-700 dark:text-surface-300 sm:grid-cols-2">
        {qualitativeDimensions.map(key => {
          const result = review.dimension_results?.find(entry => entry.dimension === key);
          return <div key={key} className="min-w-0">
            <dt className="font-semibold">{dimensions[key].label}</dt>
            <dd className="mt-0.5 text-surface-600 dark:text-surface-400">{dimensions[key].prompt}</dd>
            {result && <dd className="mt-1"><strong>{result.outcome.toUpperCase()}</strong> · {result.reason}</dd>}
            <dd className="mt-1 whitespace-pre-wrap break-words">{scores[key].justification}</dd>
            {result?.remediation && <dd className="mt-1">{result.remediation}</dd>}
          </div>;
        })}
      </dl>
    </section>
  );
}
