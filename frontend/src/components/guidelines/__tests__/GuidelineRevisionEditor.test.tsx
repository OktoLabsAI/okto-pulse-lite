import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { CONTEXTUAL_HELP_EVENT } from '@/components/help';
import type {
  GuidelineMetric,
  GuidelineRevisionDetail,
} from '@/types/policy-governance';

const policyApiMock = vi.hoisted(() => ({
  listGuidelineRevisions: vi.fn(),
  getGuidelineRevision: vi.fn(),
  createGuidelineRevision: vi.fn(),
  retireGuideline: vi.fn(),
}));
const permissionState = vi.hoisted(() => ({
  isLoading: false,
  error: null as Error | null,
  ownerReviewRequired: false,
  allowed: new Set<string>(),
}));

vi.mock('@/services/policy-governance-api', async () => {
  const actual = await vi.importActual<
    typeof import('@/services/policy-governance-api')
  >('@/services/policy-governance-api');
  return {
    ...actual,
    usePolicyGovernanceApi: () => policyApiMock,
  };
});
vi.mock('@/hooks/usePermissions', () => ({
  usePermissions: () => ({
    preset: 'Custom',
    isLoading: permissionState.isLoading,
    error: permissionState.error,
    ownerReviewRequired: permissionState.ownerReviewRequired,
    has: (flag: string) => permissionState.allowed.has(flag),
  }),
}));

import { GuidelineRevisionEditor } from '../GuidelineRevisionEditor';
import { PolicyGovernanceApiError } from '@/services/policy-governance-api';

const guideline = {
  id: 'guideline-1',
  title: 'Delivery quality',
  content: 'Legacy projection',
  tags: ['delivery'],
  scope: 'global' as const,
  board_id: null,
  owner_id: 'owner-1',
  version: 2,
  created_at: '2026-07-29T00:00:00Z',
  updated_at: '2026-07-29T01:00:00Z',
};

const metric: GuidelineMetric = {
  metric_id: 'metric-1',
  code: 'evidence_strength',
  title: 'Evidence strength',
  description: 'How strongly evidence supports the proposal.',
  evaluation_rubric: '0 has no evidence; 100 has independently traceable evidence.',
  target_entity_types: ['spec'],
  direction: 'minimum',
  default_threshold: 70,
};

function revision(
  metrics: GuidelineMetric[] = [],
): GuidelineRevisionDetail {
  return {
    projection: 'detail',
    revision_id: 'revision-2',
    guideline_id: guideline.id,
    revision_number: 2,
    semantic_version: '1.1.0',
    title: guideline.title,
    content: 'Ship only after evidence is attached.',
    revision_digest: 'a'.repeat(64),
    metrics,
    created_by: 'author-1',
    created_at: '2026-07-29T01:00:00Z',
    parent_revision_id: 'revision-1',
    tags: ['delivery'],
  };
}

function authority(latest: GuidelineRevisionDetail) {
  return {
    guideline: {
      guideline_id: guideline.id,
      owner_id: guideline.owner_id,
      scope: 'global',
      created_at: guideline.created_at,
      context_scope: 'all',
    },
    revision: {
      revision_id: latest.revision_id,
      guideline_id: latest.guideline_id,
      revision_number: latest.revision_number,
      semantic_version: latest.semantic_version,
      title: latest.title,
      content: latest.content,
      revision_digest: latest.revision_digest,
      metrics: latest.metrics,
      created_by: latest.created_by,
      created_at: latest.created_at,
      parent_revision_id: latest.parent_revision_id,
      tags: latest.tags,
    },
    head: {
      guideline_id: guideline.id,
      revision_id: latest.revision_id,
      revision_number: latest.revision_number,
      semantic_version: latest.semantic_version,
      head_revision: latest.revision_number,
      updated_at: latest.created_at,
    },
  };
}

function grant(...permissions: string[]) {
  permissionState.allowed = new Set(permissions);
}

function renderEditor(latest = revision()) {
  policyApiMock.listGuidelineRevisions.mockResolvedValue({
    items: [latest],
    limit: 10,
    has_more: false,
  });
  policyApiMock.getGuidelineRevision.mockResolvedValue(authority(latest));
  return render(
    <GuidelineRevisionEditor
      boardId="board-1"
      guideline={guideline}
      adoptedRevision={{
        semanticVersion: '1.0.0',
        revisionId: 'revision-1',
        bindingRevision: 4,
      }}
      onClose={vi.fn()}
      onChanged={vi.fn()}
    />,
  );
}

describe('GuidelineRevisionEditor', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    permissionState.isLoading = false;
    permissionState.error = null;
    permissionState.ownerReviewRequired = false;
    grant(
      'guidelines.revisions.read',
      'guidelines.revisions.create',
      'guidelines.revisions.retire',
      'guidelines.metrics.author',
    );
    policyApiMock.createGuidelineRevision.mockResolvedValue({
      status: 'applied',
      revision: { ...authority(revision()).revision, semantic_version: '1.2.0' },
      head: authority(revision()).head,
      minimum_bump: 'minor',
      rejection_code: null,
    });
  });

  it('shows fixed Confidence and all legacy metrics without exposing authoring', async () => {
    const historical = revision([{ ...metric, target_entity_types: ['spec', 'card'] }]);
    renderEditor(historical);

    expect(await screen.findByText('Semantic metrics')).toBeInTheDocument();
    expect(screen.getByTestId('system-confidence-metric')).toHaveTextContent('System-owned');
    expect(screen.getByTestId('semantic-metrics-readonly')).toBeInTheDocument();
    expect(screen.getByText(metric.title)).toBeInTheDocument();
    expect(screen.getByText(metric.description)).toBeInTheDocument();
    expect(screen.getByText(metric.evaluation_rubric)).toBeInTheDocument();
    expect(screen.getByText('Spec, Card')).toBeInTheDocument();
    expect(screen.getByText('At least 70')).toBeInTheDocument();
    expect(screen.getByText('metric-1 · evidence_strength')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /\b(?:add|remove)\b.*metric/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Metric title')).not.toBeInTheDocument();
    expect(policyApiMock.createGuidelineRevision).not.toHaveBeenCalled();
  });

  it('refuses an unsupported wire target without offering conversion or writing', async () => {
    const invalid = { ...metric, target_entity_types: ['sprint'] } as unknown as GuidelineMetric;
    renderEditor(revision([invalid]));

    await screen.findByTestId('semantic-metrics-readonly');
    expect(screen.queryAllByText('sprint').length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'New title' } });
    const save = screen.getByTestId('create-guideline-revision');
    expect(save).toBeDisabled();
    expect(screen.getByRole('alert')).toHaveTextContent('Metric entity type is unsupported.');
    expect(screen.queryByRole('button', { name: /historical Sprint/i })).not.toBeInTheDocument();
    fireEvent.click(save);
    expect(policyApiMock.createGuidelineRevision).not.toHaveBeenCalled();
  });

  it('keeps edits and the idempotency key on retry, but changes the key for a new payload', async () => {
    policyApiMock.createGuidelineRevision.mockRejectedValue(new Error('Connection lost'));
    renderEditor();
    await screen.findByText('Context-only guideline');
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Updated title' } });
    const save = screen.getByTestId('create-guideline-revision');
    fireEvent.click(save);
    await screen.findByText('Connection lost');
    const first = policyApiMock.createGuidelineRevision.mock.calls[0][2];
    expect(screen.getByLabelText('Title')).toHaveValue('Updated title');
    fireEvent.click(save);
    await waitFor(() => expect(policyApiMock.createGuidelineRevision).toHaveBeenCalledTimes(2));
    await screen.findByText('Connection lost');
    expect(policyApiMock.createGuidelineRevision.mock.calls[1][2]).toEqual(first);
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Another title' } });
    fireEvent.click(save);
    await waitFor(() => expect(policyApiMock.createGuidelineRevision).toHaveBeenCalledTimes(3));
    expect(policyApiMock.createGuidelineRevision.mock.calls[2][2].idempotency_key)
      .not.toBe(first.idempotency_key);
    await screen.findByText('Connection lost');
  });

  it('shows the required bump and preserves the draft after semantic rejection', async () => {
    policyApiMock.createGuidelineRevision.mockRejectedValue(new PolicyGovernanceApiError({
      status: 400, kind: 'under_bump', code: 'under_bump',
      category: 'invalid_argument', message: 'Version too low', retryable: false,
      nextAction: 'increase_semantic_version',
      details: { minimum_bump: 'minor', minimum_semantic_version: '1.2.0' },
    }));
    renderEditor();
    await screen.findByText('Context-only guideline');
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Unsaved title' } });
    fireEvent.click(screen.getByTestId('create-guideline-revision'));
    await screen.findByText('The selected version bump is too low. Minimum required: minor.');
    expect(screen.getByLabelText('Title')).toHaveValue('Unsaved title');
    expect(screen.getByLabelText('Version bump')).toHaveValue('patch');
  });

  it('reports a native noop without claiming that a revision was created', async () => {
    policyApiMock.createGuidelineRevision.mockResolvedValue({
      status: 'noop', revision: null, head: null, minimum_bump: null,
    });
    renderEditor();
    await screen.findByText('Context-only guideline');
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Canonical equivalent' } });
    fireEvent.click(screen.getByTestId('create-guideline-revision'));
    await screen.findByText('No changes to publish. The current revision was preserved.');
    expect(screen.queryByText(/Created v/)).not.toBeInTheDocument();
  });

  it('opens the dedicated semantic help from the editor', async () => {
    const listener = vi.fn();
    window.addEventListener(CONTEXTUAL_HELP_EVENT, listener);
    renderEditor();
    await screen.findByText('Semantic metrics');

    fireEvent.click(screen.getByTestId('semantic-metrics-help'));

    expect(listener).toHaveBeenCalledWith(
      expect.objectContaining({
        detail: { sectionId: 'semantic-guideline-metrics' },
      }),
    );
    window.removeEventListener(CONTEXTUAL_HELP_EVENT, listener);
  });

  it('fails closed when revision-create authority is absent', async () => {
    grant('guidelines.revisions.read');
    renderEditor();

    expect(await screen.findByText(/Revision history is read-only/i))
      .toBeInTheDocument();
    expect(screen.queryByTestId('add-semantic-metric')).not.toBeInTheDocument();
    expect(screen.getByTestId('create-guideline-revision')).toBeDisabled();
  });

  it('preserves current metrics in a text-only revision without metric-author authority', async () => {
    grant(
      'guidelines.revisions.read',
      'guidelines.revisions.create',
    );
    renderEditor(revision([metric]));

    expect(await screen.findByTestId('semantic-metrics-readonly')).toBeInTheDocument();
    expect(screen.getByText(metric.title)).toBeInTheDocument();
    expect(screen.queryByLabelText('Metric title')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Guideline body'), {
      target: {
        value: 'Ship only after evidence is independently attached.',
      },
    });
    const create = screen.getByTestId('create-guideline-revision');
    expect(create).toBeEnabled();
    fireEvent.click(create);

    await waitFor(() => {
      expect(policyApiMock.createGuidelineRevision).toHaveBeenCalledWith(
        'board-1',
        guideline.id,
        {
          idempotency_key: expect.any(String),
          declared_semantic_version: '1.1.1',
          patch: { content: 'Ship only after evidence is independently attached.' },
        },
      );
    });
  });

});
