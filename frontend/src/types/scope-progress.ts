export interface ScopeProgressMetric {
  completed: number;
  total: number;
  percent: number | 'unknown';
}

export interface CardScopeProgress {
  implementation?: ScopeProgressMetric;
  verification?: ScopeProgressMetric;
}

export interface ScopeProgressItem {
  kind: 'criterion' | 'scenario' | 'scope';
  id: string;
  label: string;
  status: 'done' | 'pending' | 'blocked' | 'unassigned' | 'ambiguous' | 'passed' | 'failed' | 'not_run' | 'stale';
  blocking: boolean;
  reason: string | null;
  reported_status?: ScopeProgressItem['status'] | null;
  reported_by?: string | null;
  reported_at?: string | null;
  summary?: string | null;
  verification_status?: 'passed' | 'failed' | 'blocked' | 'stale' | null;
  verification_id?: string | null;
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

export interface ScopeRequirementProgressItem {
  ref: string;
  label: string;
  criterion_ids: string[];
  scenario_ids: string[];
  implementation: 'pending' | 'partial' | 'reported' | 'blocked' | 'not_required';
  verification: 'waiting' | 'pending' | 'verified' | 'blocked' | 'failed' | 'stale' | 'not_required';
  next_step: string | null;
}

export interface TaskProgressUpdate {
  expected_revision: number;
  expected_spec_revision: number;
  request_id: string;
  summary: string;
  checkpoint: {
    material_change: 'none' | 'unknown';
    source_state: { workspace_state: 'unknown'; recoverability: 'unknown' };
    remaining: string;
  };
  criterion_results?: { criterion_id: string; status: 'done' | 'pending' | 'blocked' }[];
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
  blocking_count: number | null;
  completion_gate?: ScopeProgressGate | null;
  verified?: ScopeProgressMetric;
  latest_completion_report?: {
    source: 'move_to_done' | 'move_to_validation';
    author_id?: string;
    created_at?: string;
    completeness: number;
    completeness_justification: string;
    drift: number;
    drift_justification: string;
  } | null;
  latest_checkpoint?: {
    summary: string;
    remaining: string;
    created_at: string;
    actor_id: string;
    source_state: { workspace_state: string; recoverability: string; source_ref?: string; declared_revision?: string };
    progress: { impact_delta?: { files?: { repo: string; path: string; note?: string }[] } | null };
  } | null;
  snapshot_id: string;
  projection_id?: string | null;
  projection_current?: boolean | null;
  items: ScopeProgressItem[];
  next_cursor: string | null;
  card_implementation?: Record<string, ScopeProgressMetric> | null;
  card_verification?: Record<string, ScopeProgressMetric> | null;
  requirement_progress?: { items: ScopeRequirementProgressItem[]; truncated: boolean } | null;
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
