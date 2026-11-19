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
