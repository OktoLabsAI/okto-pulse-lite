import { useEffect, useMemo, useState } from 'react';
import { READINESS_CHANGED } from '@/lib/readinessEvents';
import { useDashboardApi } from '@/services/api';
import type { CardSummary } from '@/types';
import type { CardScopeProgress } from '@/types/scope-progress';
import { isRetriableReadinessError } from './readinessTransport';

export function useBoardCardProgress(boardId: string, cards: CardSummary[], enabled: boolean, revision: string) {
  const api = useDashboardApi();
  const specKey = useMemo(() => JSON.stringify([...new Set(cards
    .filter(card => !card.archived && card.status !== 'cancelled')
    .flatMap(card => card.spec_id ? [card.spec_id] : []))].sort()), [cards]);
  const specs = useMemo(() => JSON.parse(specKey) as string[], [specKey]);
  const key = JSON.stringify([boardId, specs, revision]);
  const [result, setResult] = useState<{
    api: typeof api; boardId: string; metrics: Map<string, { specId: string; progress: CardScopeProgress }>;
  }>();

  useEffect(() => {
    if (!enabled || !specs.length) {
      setResult(undefined);
      return;
    }
    const controller = new AbortController();
    let loading = false;

    async function refresh() {
      if (loading || controller.signal.aborted || document.visibilityState !== 'visible') return;
      loading = true;
      const metrics = new Map<string, { specId: string; progress: CardScopeProgress }>();
      const retryable = new Set<string>();
      let index = 0;
      async function worker() {
        while (!controller.signal.aborted && index < specs.length) {
          const specId = specs[index++];
          try {
            const value = await api.getScopeProgress(boardId, specId,
              { includeCardImplementation: true, limit: 1, summaryOnly: true }, controller.signal);
            if (value.board_id === boardId && value.spec_id === specId && value.card_id === null) {
              const implementation = value.card_implementation ?? {};
              const verification = value.card_verification ?? {};
              for (const id of new Set([...Object.keys(implementation), ...Object.keys(verification)])) {
                metrics.set(id, { specId, progress: { implementation: implementation[id], verification: verification[id] } });
              }
            }
          } catch (error) {
            if (isRetriableReadinessError(error)) retryable.add(specId);
          }
        }
      }
      await Promise.all(Array.from({ length: Math.min(3, specs.length) }, worker));
      if (!controller.signal.aborted) {
        setResult(previous => {
          const retained = previous?.api === api && previous.boardId === boardId
            ? [...previous.metrics].filter(([, metric]) => retryable.has(metric.specId)) : [];
          return { api, boardId, metrics: new Map([...retained, ...metrics]) };
        });
      }
      loading = false;
    }

    void refresh();
    const poll = window.setInterval(refresh, 15000);
    window.addEventListener(READINESS_CHANGED, refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      controller.abort();
      window.clearInterval(poll);
      window.removeEventListener(READINESS_CHANGED, refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [api, boardId, enabled, key, specs]);

  if (!enabled || result?.api !== api || result.boardId !== boardId) return {};
  return Object.fromEntries(cards.flatMap(card => {
    const current = result.metrics.get(card.id);
    return current && current.specId === card.spec_id && !card.archived && card.status !== 'cancelled'
      ? [[card.id, current.progress] as const] : [];
  }));
}
