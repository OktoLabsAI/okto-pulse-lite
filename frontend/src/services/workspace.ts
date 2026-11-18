import { useEffect, useState } from 'react';

export interface Item {
  entity_type: string;
  id: string;
  project_id: string;
  ref: string;
  revision: number;
  state: string;
  archived: boolean;
  title: string;
}

export interface Entity extends Item {
  name?: string;
  card_id?: string;
  content_revision?: number;
  created_at?: string;
  source?: string;
  text?: string;
  relation?: string;
  repository_paths?: string[];
  rules?: { level: string; statement: string }[];
  kind?: string;
  purpose?: string;
  objective?: string;
  choice?: string;
  rationale?: string;
  problem?: string;
  approach?: string;
  scope?: string;
  out_of_scope?: string;
  delivery_context?: string;
  source_id?: string;
  spec_id?: string;
  requirement_id?: string;
  statement?: string;
  content?: string;
  format?: string;
  method?: string;
  criterion_ids?: string[];
  given?: string;
  when?: string;
  then?: string;
  implementation_status?: string;
  validation_status?: string;
  blocked_reason?: string;
  summary?: string;
  body?: string;
  source_ref?: string;
  target_ref?: string;
  owner_ref?: string;
  defect?: { observed: string; expected: string; reproduce: string };
}

export async function call<T>(tool: string, args: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api/v1/tools/pulse_' + tool, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(args), signal,
  });
  if (!response.ok) throw new Error('Unable to connect to Okto Pulse');
  const result = await response.json();
  if (result.status === 'error') throw new Error(result.error.message);
  return result.data;
}

export async function list(scope_ref: string, kind: string, signal?: AbortSignal): Promise<Item[]> {
  const items: Item[] = [];
  let cursor: string | null = null;
  do {
    const result: { items: Item[]; page: { next_cursor: string | null } } =
      await call('list', { scope_ref, kind, ...(cursor ? { cursor } : {}) }, signal);
    items.push(...result.items);
    cursor = result.page.next_cursor;
  } while (cursor);
  return items;
}

export async function read(item: Item, signal?: AbortSignal): Promise<Entity> {
  type Chunk = { text: string; next_cursor: string | null };
  type ReadResult = { view: 'content'; entity: Entity }
    | { view: 'resource_content'; resource: Entity; chunk: Chunk }
    | { view: 'content_chunk'; chunk: Chunk };
  const first = await call<ReadResult>('read', { ref: item.ref }, signal);
  if (first.view === 'content') return { ...item, ...first.entity };
  let text = first.chunk.text;
  let cursor = first.chunk.next_cursor;
  while (cursor) {
    const next = await call<ReadResult>('read', { ref: item.ref, cursor }, signal);
    if (next.view !== first.view) throw new Error('The document changed. Refresh it before reading again.');
    text += next.chunk.text;
    cursor = next.chunk.next_cursor;
  }
  const entity = first.view === 'resource_content' ? { ...first.resource, content: text } : JSON.parse(text) as Entity;
  return { ...item, ...entity };
}

export async function details(scope: string, kind: string, signal?: AbortSignal) {
  return Promise.all((await list(scope, kind, signal)).map(item => read(item, signal)));
}

export function useQuery<T>(load: (signal: AbortSignal) => Promise<T>, dependencies: readonly unknown[]) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    setError(undefined);
    load(abort.signal).then(value => {
      if (!abort.signal.aborted) setData(value);
    }).catch((err: Error) => {
      if (!abort.signal.aborted) setError(err.message);
    }).finally(() => {
      if (!abort.signal.aborted) setLoading(false);
    });
    return () => abort.abort();
  }, dependencies);
  return { data, error, loading };
}

export const labelState = (state: string) => state.replaceAll('_', ' ').replace(/(^| )\w/g, s => s.toUpperCase());
export const projectRef = (id: string) => 'pulse-lite://projects/' + id;

export const save = (kind: string, args: object) => call<{ entity: Item }>(kind + '_save', args);
export const change = (item: Item, action: string, reason?: string) => call('transition', {
  project_id: item.project_id, target_type: item.entity_type, target_id: item.id,
  expected_revision: item.revision, action, ...(reason ? { reason } : {}),
});
