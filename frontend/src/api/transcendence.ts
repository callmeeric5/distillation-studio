export type Scenario = 'everyday' | 'hoarder' | 'private';
export type Level = 'low' | 'medium' | 'high';
export type Organisation = {
  id: string;
  site: string;
  type: string;
  domain: string;
  risk: number;
  level: Level;
  found: string[];
  signals: string[];
  marketing: boolean;
  emails: number;
  first_seen: string;
  last_seen: string;
  deletion_url: string | null;
  requested_at: string | null;
  erased_at: string | null;
  days_left: number | null;
  status: 'todo' | 'pending' | 'erased';
};
export type Notice = {
  id: string;
  title: string;
  message: string;
  created_at: string;
  read_at: string | null;
};
export type Snapshot = {
  scenario: Scenario;
  messages: number;
  expires_at: string;
  organisations: Organisation[];
  notifications: Notice[];
  summary: {
    total: number;
    average_risk: number;
    dormant: number;
    levels: Record<Level, number>;
    types: { type: string; count: number; average_risk: number }[];
    years: { year: number; count: number }[];
    top: Pick<Organisation, 'site' | 'id' | 'risk'>[];
  };
};
export type Letter = {
  subject: string;
  body: string;
  generated_by: 'llm' | 'template';
  warnings: string[];
};
const root = '/api/projects/transcendence';
export class ExpiredDemo extends Error {}

async function request<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(root + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal,
    cache: 'no-store',
  });
  if (response.status === 401) throw new ExpiredDemo('Session expired. Scan a new inbox.');
  if (!response.ok) throw new Error('Unable to complete this action. Please try again.');
  return response.status === 204 ? (undefined as T) : response.json();
}

export const demoApi = {
  session: () => request<Snapshot | null>('/session'),
  scan: (scenario: Scenario) => request<Snapshot>('/scan', 'POST', { scenario }),
  reset: () => request<void>('/session', 'DELETE'),
  draft: (id: string) => request<Letter>(`/organisations/${id}/draft`, 'POST'),
  track: (id: string, action: 'request' | 'erased') =>
    request<Snapshot>(`/organisations/${id}/${action}`, 'POST'),
  read: (ids: string[]) => request<Snapshot>('/notifications/read', 'PATCH', { ids }),
  search: (query: string, signal: AbortSignal) =>
    request<string[]>('/search?' + query, 'GET', undefined, signal),
  exportUrl: (format: 'csv' | 'json', query: string) => root + '/export/' + format + '?' + query,
};
