import { renderHook } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { useDashboardApi } from '../api';

vi.mock('@/contexts/ApiContext', async () => {
  const { AuthenticatedFetch } = await import('@/lib/authFetch');
  const client = new AuthenticatedFetch(async () => null, '/api/v1');
  return { useApiClient: () => client };
});

afterEach(() => vi.unstubAllGlobals());

it('accepts the empty successful guideline unlink response', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal('fetch', fetch);
  const { result } = renderHook(() => useDashboardApi());

  await expect(result.current.unlinkGuidelineFromBoard('board', 'guideline')).resolves.toBeUndefined();
  expect(fetch).toHaveBeenCalledWith(
    '/api/v1/boards/board/guidelines/guideline', expect.objectContaining({ method: 'DELETE' }),
  );
});

it('propagates a guideline unlink conflict to the panel', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(
    { code: 'conflict', message: 'The guideline policy operation conflicts with current state.' },
    { status: 409 },
  )));
  const { result } = renderHook(() => useDashboardApi());

  await expect(result.current.unlinkGuidelineFromBoard('board', 'guideline'))
    .rejects.toMatchObject({ name: 'AuthenticatedFetchError', status: 409, code: 'conflict' });
});
