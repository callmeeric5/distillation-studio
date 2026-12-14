import { useEffect, useState, type FormEvent } from 'react';

import {
  recovery,
  RecoveryError,
  type Answers,
  type Config,
  type NewCase,
  type Policy,
  type RecoveryCase,
  type Service,
} from './api/orderRecoveryAgent';
import { CollapsibleDescription } from './components/CollapsibleDescription';

const button =
  'min-h-10 rounded-lg border border-[#e8e3d6] bg-[#fffdf8] px-4 py-2 text-sm font-semibold text-[#30302e] transition hover:bg-[#f4f1e8] disabled:opacity-50';
const primary =
  'min-h-11 rounded-lg bg-[#c96442] px-5 py-2 text-sm font-bold text-[#faf9f5] transition hover:bg-[#b65334] disabled:opacity-50';
const field =
  'w-full min-w-0 rounded-lg border border-[#d8d1c2] bg-[#fffdf8] p-3 text-base font-normal text-[#30302e] focus:border-[#c96442]';
const label = 'grid min-w-0 gap-2 text-sm font-semibold text-[#5e5d59]';
const title = 'font-serif text-2xl tracking-tight text-[#171715]';
const muted = 'text-sm leading-6 text-[#5e5d59]';
const panel = 'rounded-xl border border-[#e8e3d6] bg-[#faf9f5] p-4 sm:p-5';
const methods = { expedite: 'Express delivery', redirect: 'Office reception', reserve_inventory: 'Pickup' };
const phases = {
  WAIT_USER: 'Awaiting preferences',
  WAIT_APPROVAL: 'Awaiting approval',
  RESOLVED: 'Resolved',
  HANDOFF: 'Handed off',
  RUNNING: 'Processing',
  VERIFYING: 'Verifying',
  EXECUTING: 'Executing',
};
const states = {
  transit: 'In transit',
  missed: 'Missed delivery',
  delayed: 'Delayed',
  delivered: 'Delivered',
  reserved: 'Reserved',
  ...methods,
};
const money = (cents: number) => '€' + (cents / 100).toFixed(2);
const when = (date: string) =>
  new Date(date).toLocaleString('en-GB', {
    timeZone: 'Europe/Paris',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
const clock = (ts: number) => new Date(ts * 1000).toLocaleTimeString('en-GB', { timeZone: 'Europe/Paris' });

type Recent = Pick<RecoveryCase, 'id' | 'oid' | 'phase'>;

function recentCases(): Recent[] {
  return JSON.parse(sessionStorage.getItem('recovery.history') || '[]');
}

function remember(c: RecoveryCase) {
  const others = recentCases().filter((item) => item.id !== c.id);
  sessionStorage.setItem(
    'recovery.history',
    JSON.stringify([{ id: c.id, oid: c.oid, phase: c.phase }, ...others]),
  );
}

function KeyField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <label className={label}>
      DeepSeek API key
      <input
        className={field}
        type="password"
        autoComplete="off"
        maxLength={512}
        required
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Enter your key"
      />
      <span className="text-sm font-normal leading-5">
        Your goal and simulated order go to DeepSeek. Usage may incur charges. Your key stays in page memory
        and is sent only with requests for this model.
      </span>
    </label>
  );
}

function NewCaseForm({
  config,
  current,
  onStart,
  onCancel,
}: {
  config: Config;
  current: RecoveryCase | null;
  onStart: (input: NewCase, key: string) => void;
  onCancel: () => void;
}) {
  const [policy, setPolicy] = useState<Policy>(current?.policy ?? 'fixed');
  const [key, setKey] = useState('');
  const [example, setExample] = useState(
    () =>
      Object.keys(config.examples).find(
        (id) =>
          current?.authorization !== 'confirmed' &&
          config.examples[id].goal === current?.goal &&
          config.examples[id].scenario === current?.scenario,
      ) ?? (current ? '' : 'office'),
  );
  const [scenario, setScenario] = useState(current?.scenario ?? 'mixed');
  const [goal, setGoal] = useState(current?.goal ?? config.goal);
  const preset = config.examples[example];
  const [review, setReview] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onStart(
      {
        goal: goal.trim(),
        scenario,
        policy,
        handling: review ? 'review' : 'automatic',
        example: example || undefined,
      },
      key,
    );
  }
  return (
    <form className="grid min-w-0 gap-5" onSubmit={submit}>
      <h4 className={title}>New case</h4>
      <label className={label}>
        Customer request
        <select
          className={field}
          value={example}
          onChange={(event) => {
            const id = event.target.value;
            const item = config.examples[id];
            setExample(id);
            if (item) {
              setScenario(item.scenario);
              setGoal(item.goal);
            }
          }}
        >
          <option value="">Custom request</option>
          {Object.entries(config.examples).map(([id, entry]) => (
            <option key={id} value={id}>
              {entry.label}
            </option>
          ))}
        </select>
      </label>
      <label className={label}>
        Scenario
        <select
          className={field}
          name="scenario"
          value={scenario}
          onChange={(event) => {
            setScenario(event.target.value);
            setExample('');
          }}
        >
          {Object.entries(config.scenarios).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className={label}>
        Customer goal
        <textarea
          className={field}
          name="goal"
          rows={3}
          maxLength={240}
          required
          value={goal}
          onChange={(event) => {
            setGoal(event.target.value);
            setExample('');
          }}
        />
        <span className="font-normal">
          Use fictional details only. Try a weekday and time in English or Chinese.
        </span>
      </label>
      <label className={label}>
        Decision policy
        <select
          className={field}
          value={policy}
          onChange={(e) => {
            setPolicy(e.target.value as Policy);
            setKey('');
          }}
        >
          {Object.entries(config.policies).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      {preset?.allowed.length > 0 ? (
        <p className={muted}>
          Saved checkout permissions · {preset.allowed.map((m) => methods[m]).join(' · ')}
        </p>
      ) : (
        <p className={muted}>No saved permissions. The agent will ask before changing a delivery.</p>
      )}
      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 size-5 shrink-0 accent-[#c96442]"
          checked={review}
          onChange={(event) => setReview(event.target.checked)}
        />
        <span>
          Require operator approval before booking
          <span className={muted + ' block'}>
            Leave unchecked to automatically book an authorized, no-fee option within budget.
          </span>
        </span>
      </label>
      {policy === 'deepseek' && <KeyField value={key} onChange={setKey} />}
      <div className="flex flex-wrap gap-3">
        <button className={primary} disabled={!goal.trim() || (policy === 'deepseek' && !key.trim())}>
          Start simulation
        </button>
        {current && (
          <button className={button} type="button" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}

function Order({ c }: { c: RecoveryCase }) {
  return (
    <section className={panel}>
      <h4 className={title}>Order status</h4>
      {c.packages.map((pkg) => (
        <div className="border-b border-[#e8e3d6] py-4 last:border-b-0" key={pkg.id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 font-semibold">
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5v4" />
              </svg>
              {pkg.id} · {pkg.sku} × {pkg.qty}
            </span>
            <span
              className={
                'rounded-full px-3 py-1 text-xs font-semibold ' +
                (pkg.status === 'delayed' || pkg.status === 'missed'
                  ? 'bg-[#f3dfd2] text-[#8a4429]'
                  : 'bg-[#e8eee0] text-[#415234]')
              }
            >
              {states[pkg.status]}
            </span>
          </div>
          <p className={muted + ' mt-2'}>
            {pkg.status === 'delivered'
              ? 'Delivery complete'
              : pkg.status === 'missed'
                ? 'No one was home'
                : pkg.status === 'reserved' && pkg.receipt
                  ? 'Pickup at ' + pkg.receipt.site + ' · ' + when(pkg.receipt.ready)
                  : 'Expected ' + when(pkg.eta)}
          </p>
          {pkg.receipt && (
            <p className={muted}>
              Receipt {pkg.receipt.id} · Merchant {money(pkg.receipt.cost)}
            </p>
          )}
        </div>
      ))}
      {c.remaining !== null && (
        <div className="flex flex-wrap justify-between gap-2 pt-4 text-sm">
          <span>Remaining merchant budget</span>
          <strong>{money(c.remaining)}</strong>
        </div>
      )}
    </section>
  );
}

function Preferences({
  c,
  onAnswer,
  onCancel,
}: {
  c: RecoveryCase;
  onAnswer: (data: Answers) => void;
  onCancel: () => void;
}) {
  const info = c.deadline;
  const [deadline, setDeadline] = useState(info.options[0]?.value ?? 'custom');
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    onAnswer({
      preferred: values.get('preferred') as Answers['preferred'],
      pickup: values.get('pickup') === 'yes',
      deadline: deadline === 'custom' ? String(values.get('cutoff')) : deadline,
      redirect: values.has('redirect'),
      expedite: values.has('expedite'),
    });
  }
  return (
    <form onSubmit={submit} className="grid gap-5">
      <div>
        <h4 className={title}>
          {c.alternative ? 'Can you accept a later delivery?' : 'Confirm preferences'}
        </h4>
        {c.alternative && (
          <p className="mt-2 text-[#8a4429]">
            The earliest option is {when(c.alternative)}. Choose a later cutoff to continue, or keep the
            original deadline for operator review. Nothing has been booked.
          </p>
        )}
        <p className={muted + ' mt-1'}>Choose which alternatives you accept at no extra charge.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={label}>
          Pickup
          <select
            className={field}
            name="pickup"
            required
            defaultValue={c.pickup === null ? '' : c.pickup ? 'yes' : 'no'}
          >
            <option disabled value="">
              Choose an option
            </option>
            <option value="yes">Allow free pickup</option>
            <option value="no">No pickup</option>
          </select>
        </label>
        <label className={label}>
          Deadline (Paris time)
          <select className={field} value={deadline} onChange={(e) => setDeadline(e.target.value)}>
            {info.options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
            <option value="custom">Custom date and time</option>
          </select>
        </label>
      </div>
      {deadline === 'custom' && (
        <label className={label}>
          Receive before
          <input
            type="datetime-local"
            className={field}
            name="cutoff"
            required
            min={info.minimum}
            max={info.maximum}
            defaultValue={info.local}
          />
        </label>
      )}
      {(Object.keys(c.services) as Service[]).map((service) => (
        <label key={service} className="flex items-center gap-3">
          <input
            type="checkbox"
            className="size-5 shrink-0 accent-[#c96442]"
            name={service}
            defaultChecked={c.services[service]}
          />
          {service === 'redirect' ? 'Allow delivery to office reception' : 'Allow express delivery'}
        </label>
      ))}
      <label className={label}>
        Preferred method
        <select name="preferred" className={field} defaultValue={c.preference_setting}>
          <option value="request">
            Use customer request
            {c.preferred && c.preference_setting === 'request' ? ' · ' + methods[c.preferred] : ''}
          </option>
          <option value="earliest">Earliest available</option>
          <option value="reserve_inventory">Free pickup</option>
          {(Object.keys(c.services) as Service[]).map((service) => (
            <option key={service} value={service}>
              {methods[service]}
            </option>
          ))}
        </select>
        <span className="font-normal">
          Only allow methods you would accept if your first choice is unavailable.
        </span>
      </label>
      <div className="flex flex-wrap gap-3">
        <button className={primary}>
          {c.handling === 'automatic' ? 'Confirm and book if eligible' : 'Confirm and continue'}
        </button>
        {c.phase === 'WAIT_APPROVAL' && (
          <button type="button" className={button} onClick={onCancel}>
            Back to approval
          </button>
        )}
      </div>
    </form>
  );
}

function Options({ c }: { c: RecoveryCase }) {
  if (!c.options.length) return null;
  return (
    <div className="grid gap-3">
      {c.explanation && !c.stale && <p className={muted}>{c.explanation}</p>}
      <div className="overflow-hidden rounded-xl border border-[#e8e3d6]">
        {c.options.map((o) => {
          const selected = o.site === c.proposal?.site;
          return (
            <div
              className={
                'flex flex-wrap items-center justify-between gap-2 border-b border-[#e8e3d6] p-3 last:border-0 ' +
                (selected ? 'bg-[#f7f2e8]' : '')
              }
              key={o.site}
            >
              <div>
                <strong>
                  {methods[o.action]}
                  {o.action === 'reserve_inventory' && ' at ' + o.site}
                </strong>
                <p className={muted}>
                  {when(o.ready)} · Merchant {money(o.cost)} · Customer {money(o.fee)}
                </p>
              </div>
              <span className="text-sm font-semibold text-[#8a4429]">
                {selected ? (c.stale ? 'Changed' : c.phase === 'RESOLVED' ? 'Booked' : 'Proposed') : o.reason}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Approval({
  c,
  edit,
  change,
  decide,
}: {
  c: RecoveryCase;
  edit: () => void;
  change: () => void;
  decide: (approved: boolean) => void;
}) {
  const p = c.proposal;
  if (!p) return null;
  return (
    <section className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className={title}>Recovery options</h4>
        <button className="text-sm font-semibold text-[#8a4429] hover:underline" onClick={edit}>
          Edit preferences
        </button>
      </div>
      <Options c={c} />
      <div>
        <h5 className="text-lg font-semibold">
          Proposal v{p.version} · {methods[p.action]} for {p.shipment}
        </h5>
        <p className={muted}>
          Before approval, check the selected method and cost. Expires at {clock(p.expires)}.
        </p>
        <p className={muted}>
          Approval digest <code>{p.digest.slice(0, 16)}…</code>
        </p>
      </div>
      {c.stale ? (
        <p className="text-[#8a4429]">
          Availability changed. Approve this version to trigger a fresh check and search again.
        </p>
      ) : (
        p.version > 1 && (
          <p className="text-[#8a4429]">
            The previous proposal is no longer valid. Review and approve this replacement separately.
          </p>
        )
      )}
      <div className="flex flex-wrap gap-2">
        <button className={primary} onClick={() => decide(true)}>
          Approve v{p.version}
        </button>
        <button className={button} onClick={() => decide(false)}>
          Reject
        </button>
      </div>
      {c.change && (
        <div className="flex flex-wrap items-center gap-3 border-t border-[#e8e3d6] pt-4">
          <button className={button} onClick={change}>
            {c.change === 'capacity' ? 'Fill carrier slots' : 'Sell out site A'}
          </button>
          <span className={muted}>Try this before approval to test replanning.</span>
        </div>
      )}
    </section>
  );
}

function Activity({ c }: { c: RecoveryCase }) {
  const [all, setAll] = useState(false);
  const events = c.events.filter((e) => all || !['decision', 'dispatch'].includes(e.name));
  return (
    <section className="min-w-0 border-t border-[#e8e3d6] pt-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h4 className={title}>Agent activity</h4>
        <button
          className="text-sm font-semibold text-[#8a4429] hover:underline"
          onClick={() => setAll(!all)}
          aria-pressed={all}
        >
          {all ? 'Hide' : 'Show'} decisions
        </button>
      </div>
      <p className={muted}>{c.events.filter((e) => e.actor === 'tool').length} tool calls · Latest first</p>
      <div
        className="mt-2 max-h-96 overflow-auto pr-2"
        role="region"
        aria-label="Activity log"
        tabIndex={0}
        key={c.revision}
      >
        {events.reverse().map((e) => (
          <details className="border-b border-[#ece8dc] py-3 last:border-0" key={e.seq}>
            <summary className="cursor-pointer text-sm font-medium leading-6 marker:text-[var(--page-ink)]">
              {e.summary}
              <span className="block pl-4 text-xs font-normal text-[#777267]">
                {clock(e.ts)} · E{e.seq} · {e.name}
              </span>
            </summary>
            <pre className="mt-2 rounded-lg bg-[#f4f1e8] p-3 text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {JSON.stringify({ actor: e.actor, ...e.data }, null, 2)}
            </pre>
          </details>
        ))}
      </div>
    </section>
  );
}

export function OrderRecoveryAgentStudio({
  description,
  fullDescription,
  onBack,
}: {
  description: string;
  fullDescription?: string;
  onBack: () => void;
}) {
  const [config, setConfig] = useState<Config | null>(null);
  const [current, setCurrent] = useState<RecoveryCase | null>(null);
  const [mode, setMode] = useState<'work' | 'new' | 'edit'>('work');
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const settings = await recovery.config();
        if (!active) return;
        setConfig(settings);
        const previous = recentCases()[0];
        const c = previous
          ? await recovery.read(previous.id)
          : await recovery.create({
              goal: settings.goal,
              scenario: 'mixed',
              policy: 'fixed',
              example: 'office',
              handling: 'automatic',
            });
        if (active) {
          remember(c);
          setCurrent(c);
        }
      } catch (reason) {
        if (active) {
          if (reason instanceof RecoveryError && reason.status === 404)
            sessionStorage.removeItem('recovery.history');
          setError(reason instanceof Error ? reason.message : 'Could not load the simulation.');
        }
      } finally {
        if (active) setBusy(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [retry]);

  async function run(action: () => Promise<RecoveryCase>, nextKey = key) {
    setBusy(true);
    setError('');
    try {
      const c = await action();
      remember(c);
      setCurrent(c);
      setMode('work');
      setKey(c.policy === 'deepseek' && !c.result ? nextKey : '');
    } catch (reason) {
      if (reason instanceof RecoveryError && reason.status === 404) {
        sessionStorage.removeItem('recovery.history');
        setCurrent(null);
        setKey('');
      }
      if (reason instanceof RecoveryError && reason.status === 409 && current) {
        const refreshed = await recovery.read(current.id).catch(() => null);
        if (refreshed && refreshed.revision !== current.revision) {
          setCurrent(refreshed);
          remember(refreshed);
          setMode('work');
        }
      }
      setError(reason instanceof Error ? reason.message : 'Could not complete the request.');
    } finally {
      setBusy(false);
    }
  }

  const c = current;
  const modelKey = c?.policy === 'deepseek' ? key : undefined;
  const newCase = () => {
    setError('');
    setMode('new');
  };
  return (
    <article className="overflow-hidden rounded-2xl border border-[#e8e3d6] bg-[#fffdf8] text-[#171715] [overflow-wrap:anywhere]">
      <header className="border-b border-[#ece8dc] p-5 lg:p-7">
        <button className={button + ' mb-5'} onClick={onBack}>
          Back to gallery
        </button>
        <p className="text-sm font-semibold text-[#c96442]">Fun project / Order support agent</p>
        <h3 className="mt-2 font-serif text-3xl leading-tight text-[#171715] sm:text-5xl">
          Order_
          <wbr />
          Recovery_
          <wbr />
          Agent
        </h3>
        <CollapsibleDescription
          className="mt-4 max-w-4xl"
          previewText={description}
          fullText={fullDescription ?? description}
        />
      </header>
      <fieldset disabled={busy} className="min-w-0" aria-busy={busy}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e8e3d6] bg-[#faf9f5] px-5 py-4 lg:px-7">
          <div className={muted}>
            <strong className="text-[#8a4429]">Simulation</strong> · 16–22 March 2026 · Paris time
            <p>Fictional orders only. No real shipments or charges.</p>
          </div>
          <div className="flex max-w-full flex-wrap gap-2">
            {config && (
              <select
                className={button + ' max-w-full'}
                aria-label="Order history"
                value=""
                onChange={(e) => {
                  const id = e.target.value;
                  void run(() => recovery.read(id), '');
                }}
              >
                <option value="" disabled>
                  Order history
                </option>
                {recentCases().map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.oid} · {phases[item.phase]}
                  </option>
                ))}
              </select>
            )}
            {config && mode !== 'new' && (
              <button className={button} onClick={newCase}>
                + New case
              </button>
            )}
          </div>
        </div>
        <div className="grid gap-5 p-5 lg:p-7">
          <div aria-live="polite">
            {busy && (
              <p className={muted} role="status">
                Processing order…
              </p>
            )}
            {error && (
              <div
                role="alert"
                className="flex flex-wrap items-center gap-3 rounded-xl bg-[#f3dfd2] p-3 text-[#8a4429]"
              >
                {error}
                {!c && (
                  <button
                    className={button}
                    onClick={() => {
                      setBusy(true);
                      setError('');
                      setMode('work');
                      setRetry(retry + 1);
                    }}
                  >
                    Reload
                  </button>
                )}
              </div>
            )}
            {c && mode !== 'new' && (
              <div className="flex flex-wrap items-center gap-3">
                <strong className="text-lg">{c.oid}</strong>
                <span className="rounded-full bg-[#f4f1e8] px-3 py-1 text-sm font-semibold">
                  {phases[c.phase]}
                </span>
                <span className={muted}>
                  {config?.policies[c.policy]} ·{' '}
                  {c.handling === 'automatic' ? 'Automatic' : 'Operator approval'}
                </span>
                <button
                  className="text-sm font-semibold text-[#8a4429] hover:underline sm:ml-auto"
                  onClick={() => run(() => recovery.read(c.id))}
                >
                  Refresh
                </button>
              </div>
            )}
          </div>
          {config && mode === 'new' ? (
            <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
              <NewCaseForm
                config={config}
                current={c}
                onCancel={() => {
                  setMode('work');
                  setError('');
                }}
                onStart={(input, secret) => run(() => recovery.create(input, secret), secret)}
              />
              <section className={panel + ' self-start'}>
                <h4 className={title}>What can run automatically?</h4>
                <p className={muted + ' mt-3'}>
                  Try delivery to reception, free pickup or express delivery. Saved permissions let the agent
                  book immediately. Editing a request clears those permissions.
                </p>
                <p className={muted + ' mt-3'}>
                  To test replanning, choose delivery to reception and require operator approval. Fill carrier
                  slots before approving the first proposal.
                </p>
                <p className={muted + ' mt-3'}>
                  Tracking only reads the order. Refunds, lost parcels and new addresses need specialist
                  review.
                </p>
              </section>
            </div>
          ) : (
            c && (
              <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
                <div className="grid min-w-0 content-start gap-6">
                  <div className="border-l-[3px] border-[#c96442] pl-4">
                    <p className="text-sm font-semibold text-[#777267]">Customer goal</p>
                    <blockquote className="mt-1 font-serif text-xl leading-7">“{c.goal}”</blockquote>
                    {c.pickup !== null && (
                      <p className={muted + ' mt-2'}>
                        {c.authorization === 'checkout' ? 'Saved at checkout' : 'Confirmed by customer'} ·{' '}
                        {c.deadline.label} · {c.pickup ? 'Pickup allowed' : 'Pickup declined'}
                        {(Object.keys(c.services) as Service[]).map(
                          (s) => ' · ' + methods[s] + (c.services[s] ? ' allowed' : ' declined'),
                        )}
                      </p>
                    )}
                  </div>
                  <div className="lg:hidden">
                    <Order c={c} />
                  </div>
                  {modelKey !== undefined && !c.result && <KeyField value={key} onChange={setKey} />}
                  <fieldset className="min-w-0" disabled={modelKey !== undefined && !key.trim() && !c.result}>
                    {c.phase === 'WAIT_USER' || mode === 'edit' ? (
                      <Preferences
                        key={c.id + c.revision}
                        c={c}
                        onAnswer={(values) => run(() => recovery.answer(c, values, modelKey))}
                        onCancel={() => setMode('work')}
                      />
                    ) : c.phase === 'WAIT_APPROVAL' && c.proposal ? (
                      <Approval
                        c={c}
                        edit={() => setMode('edit')}
                        change={() => run(() => recovery.change(c))}
                        decide={(approved) => run(() => recovery.approve(c, approved, modelKey))}
                      />
                    ) : c.result ? (
                      <section className="grid gap-5">
                        <div className={panel}>
                          <h4 className={title}>
                            {c.phase === 'HANDOFF'
                              ? 'Operator review'
                              : !c.proposal
                                ? 'Request resolved'
                                : c.handling === 'automatic'
                                  ? 'Resolved automatically'
                                  : 'Order resolved'}
                          </h4>
                          <p className="mt-2 leading-7">{c.result}</p>
                        </div>
                        {c.phase === 'RESOLVED' && <Options c={c} />}
                        <button className={primary + ' w-fit'} onClick={newCase}>
                          Try another request
                        </button>
                      </section>
                    ) : (
                      <button className={primary} onClick={() => run(() => recovery.resume(c, modelKey))}>
                        Resume and verify
                      </button>
                    )}
                  </fieldset>
                </div>
                <aside className="grid min-w-0 content-start gap-6">
                  <div className="hidden lg:block">
                    <Order c={c} />
                  </div>
                  <Activity key={c.id} c={c} />
                </aside>
              </div>
            )
          )}
          <p className={muted}>
            Order history is limited to this tab. Sessions expire after one hour of inactivity.
          </p>
        </div>
      </fieldset>
    </article>
  );
}
