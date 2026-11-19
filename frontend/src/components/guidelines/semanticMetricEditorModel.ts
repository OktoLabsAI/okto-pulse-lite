export const DEFAULT_CONFIDENCE_THRESHOLD = 70;
export const METRIC_CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_.:-]*$/;
export const METRIC_CODE_MAX_LENGTH = 128;

export function isValidCustomMetricCode(code: string): boolean {
  const trimmed = code.trim();
  return (
    trimmed.length > 0
    && trimmed.length <= METRIC_CODE_MAX_LENGTH
    && METRIC_CODE_PATTERN.test(trimmed)
    && trimmed.toLowerCase() !== 'confidence'
  );
}

export interface SystemConfidenceMetric {
  metricId: 'confidence';
  title: 'Confidence';
  description: string;
  evaluationRubric: string;
  direction: 'minimum';
  defaultThreshold: number;
}

export const SYSTEM_CONFIDENCE_METRIC: SystemConfidenceMetric = {
  metricId: 'confidence',
  title: 'Confidence',
  description:
    'How certain the evaluator is that the assessment is supported by the available context and evidence.',
  evaluationRubric:
    'Score 0 when evidence is absent or contradictory, 50 when the conclusion is plausible but incomplete, and 100 when the conclusion is directly supported and independently traceable.',
  direction: 'minimum',
  defaultThreshold: DEFAULT_CONFIDENCE_THRESHOLD,
};
