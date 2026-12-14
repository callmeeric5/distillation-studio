const base = '/api/projects/order-recovery-agent';

export type Policy = 'fixed' | 'qwen' | 'deepseek';
export type Service = 'expedite' | 'redirect';
type Delivery = Service | 'reserve_inventory';
type Handling = 'automatic' | 'review';
type Preference = 'request' | 'earliest' | Delivery;
type Example = { label: string; scenario: string; goal: string; allowed: Delivery[] };
export type Config = {
  goal: string;
  scenarios: Record<string, string>;
  policies: Record<Policy, string>;
  examples: Record<string, Example>;
};
export type NewCase = {
  goal: string;
  scenario: string;
  policy: Policy;
  handling: Handling;
  example?: string;
};
export type Answers = {
  pickup: boolean;
  deadline: string;
  expedite: boolean;
  redirect: boolean;
  preferred: Preference;
};

type Method = {
  site: string;
  action: Delivery;
  ready: string;
  fee: number;
  cost: number;
};
type Package = {
  id: string;
  sku: string;
  qty: number;
  status: 'transit' | 'delivered' | 'missed' | 'delayed' | 'reserved' | Service;
  eta: string;
  receipt: { id: string; ready: string; site: string; cost: number } | null;
};

export type RecoveryCase = {
  id: string;
  oid: string;
  revision: number;
  scenario: string;
  handling: Handling;
  authorization: 'checkout' | 'confirmed' | null;
  preferred: Delivery | null;
  preference_setting: Preference;
  explanation: string | null;
  alternative: string | null;
  phase: 'WAIT_USER' | 'WAIT_APPROVAL' | 'RESOLVED' | 'HANDOFF' | 'RUNNING' | 'EXECUTING' | 'VERIFYING';
  goal: string;
  policy: Policy;
  pickup: boolean | null;
  services: Partial<Record<Service, boolean>>;
  deadline: {
    label: string;
    goal_label: string | null;
    options: { value: string; label: string }[];
    local: string;
    minimum: string;
    maximum: string;
  };
  packages: Package[];
  remaining: number | null;
  options: (Method & { eligible: boolean; reason: string })[];
  proposal: (Method & { shipment: string; expires: number; version: number; digest: string }) | null;
  change: 'stock' | 'capacity' | null;
  stale: boolean;
  result: string | null;
  events: {
    seq: number;
    ts: number;
    actor: string;
    name: string;
    summary: string;
    data: Record<string, unknown>;
  }[];
};

export class RecoveryError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function sessionToken() {
  let token = sessionStorage.getItem('recovery.session');
  if (!token) {
    token = Array.from(crypto.getRandomValues(new Uint8Array(32)), (byte) =>
      byte.toString(16).padStart(2, '0'),
    ).join('');
    sessionStorage.setItem('recovery.session', token);
  }
  return token;
}

async function request<T>(path: string, data?: object, key?: string): Promise<T> {
  const headers = new Headers();
  if (path !== '/config') headers.set('Authorization', 'Bearer ' + sessionToken());
  if (data) headers.set('Content-Type', 'application/json');
  if (key) headers.set('X-DeepSeek-Key', key.trim());
  const response = await fetch(base + path, {
    method: data ? 'POST' : 'GET',
    headers,
    body: data ? JSON.stringify(data) : undefined,
    cache: 'no-store',
    redirect: 'error',
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) {
    throw new RecoveryError(
      response.status,
      typeof result?.detail === 'string'
        ? result.detail
        : 'Could not load the simulation. Check your connection and try again.',
    );
  }
  return result;
}

const path = (id: string) => '/cases/' + encodeURIComponent(id);

export const recovery = {
  config: () => request<Config>('/config'),
  create: (input: NewCase, key?: string) => request<RecoveryCase>('/cases', input, key),
  read: (id: string) => request<RecoveryCase>(path(id)),
  answer: (c: RecoveryCase, values: Answers, key?: string) =>
    request<RecoveryCase>(path(c.id) + '/answers', { revision: c.revision, ...values }, key),
  approve: (c: RecoveryCase, approved: boolean, key?: string) =>
    request<RecoveryCase>(
      path(c.id) + '/approvals',
      {
        revision: c.revision,
        version: c.proposal?.version,
        digest: c.proposal?.digest,
        approved,
      },
      key,
    ),
  change: (c: RecoveryCase) => request<RecoveryCase>(path(c.id) + '/change', { revision: c.revision }),
  resume: (c: RecoveryCase, key?: string) => request<RecoveryCase>(path(c.id) + '/resume', {}, key),
};
