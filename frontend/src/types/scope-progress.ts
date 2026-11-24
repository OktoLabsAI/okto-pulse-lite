export interface ScopeProgressMetric {
  completed: number;
  total: number;
  percent: number | 'unknown';
}

export interface ScopeProgressItem {
  kind: 'criterion' | 'scenario' | 'scope';
  id: string;
  label: string;
  status: 'done' | 'pending' | 'blocked' | 'unassigned' | 'ambiguous' | 'passed' | 'failed' | 'not_run' | 'stale';
  blocking: boolean;
  reason: string | null;
}

export interface ScopeProgressGate {
  id: string;
  origin: 'lite_scope_progress';
  enabled: boolean;
  severity: 'blocking' | 'advisory';
  configuration: {
    implementation_results_required: boolean;
    criterion_links_required: boolean;
    scenario_results_required: boolean;
  };
  scope: { type: 'spec' | 'task' | 'bug' | 'test'; id: string };
  revision: number;
  evaluation_reason: string;
  result: 'pass' | 'fail' | 'skipped';
}

export interface ScopeProgress {
  board_id: string;
  spec_id: string;
  card_id: string | null;
  revision: number;
  spec_revision: number;
  lifecycle: string;
  implementation: ScopeProgressMetric;
  validation: ScopeProgressMetric;
  blocking_count: number;
  completion_gate?: ScopeProgressGate | null;
  snapshot_id: string;
  items: ScopeProgressItem[];
  next_cursor: string | null;
}

export interface BoardSpecProgress {
  spec_id: string;
  title: string;
  spec_revision: number;
  lifecycle: string;
  implementation: ScopeProgressMetric;
  validation: ScopeProgressMetric;
  blocking_count: number;
  pending_count: number;
}

export interface BoardScopeProgress {
  board_id: string;
  revision: number;
  snapshot_id: string;
  implementation: ScopeProgressMetric;
  validation: ScopeProgressMetric;
  blocking_count: number;
  total_specs: number;
  specs: BoardSpecProgress[];
  next_cursor: string | null;
}
