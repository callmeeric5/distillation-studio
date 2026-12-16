import { useEffect, useState } from 'react';
import { demoApi, type Snapshot, type Notice, type Organisation } from '../api/transcendence';
import { Sites, Pager } from './shared';
import { date } from './format';

function Bars({ title, items }: { title: string; items: [string, number][] }) {
  const max = Math.max(1, ...items.map(([, n]) => n));
  return (
    <section className="tr-box">
      <h5>{title}</h5>
      {items.map(([name, value]) => (
        <div
          className="grid grid-cols-[5.5rem_1fr_2rem] gap-2 items-center py-1.5 capitalize"
          key={name}
        >
          <span>{name}</span>
          <progress aria-label={name} value={value} max={max} />
          <span className="text-right tabular-nums">{value}</span>
        </div>
      ))}
    </section>
  );
}

export function Dashboard({
  summary: s,
  open,
}: {
  summary: Snapshot['summary'];
  open: (id: string) => void;
}) {
  return (
    <>
      <h4>Dashboard</h4>
      <p className="tr-sub">Where accounts surfaced and how their estimated risks compare.</p>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-y-4 mb-7">
        {Object.entries({
          Organisations: s.total,
          'High risk': s.levels.high,
          'Average score': s.average_risk,
          'Inactive 1y+': s.dormant,
        }).map(([label, n]) => (
          <div className="grid gap-1" key={label}>
            <span className="tr-label">{label}</span>
            <span className="font-serif text-4xl">{n}</span>
          </div>
        ))}
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <Bars title="By risk level" items={Object.entries(s.levels)} />
        <section className="tr-box">
          <h5>Highest risks</h5>
          {s.top.map((o) => (
            <button key={o.id} className="tr-choice" onClick={() => open(o.id)}>
              {o.site} <span>{o.risk} →</span>
            </button>
          ))}
        </section>
        <Bars title="By type" items={s.types.map((item) => [item.type, item.count])} />
        <Bars
          title="First seen by year"
          items={s.years.map((item) => [String(item.year), item.count])}
        />
      </div>
    </>
  );
}

export function Requests({
  rows,
  open,
  start,
}: {
  rows: Organisation[];
  open: (id: string) => void;
  start: (id: string) => void;
}) {
  return (
    <>
      <h4>Erasure requests</h4>
      <p className="tr-sub">Follow a simulated 30-day response window. No requests leave this demo.</p>
      {(['pending', 'todo', 'erased'] as const).map((status) => {
        const group = rows.filter((o) => o.status === status);
        return (
          <section key={status} className="mt-7">
            <h5>
              {{ pending: 'In progress', todo: 'To start', erased: 'Erased' }[status]} · {group.length}
            </h5>
            {!group.length ? (
              <p>No requests here yet.</p>
            ) : status === 'todo' ? (
              <Sites rows={group} open={open} start={start} />
            ) : (
              group.map((o) => (
                <div className="tr-event" key={o.id}>
                  <button className="tr-link text-left" onClick={() => start(o.id)}>
                    {o.site}
                    <small>
                      {o.erased_at ? 'Erased ' + date(o.erased_at) : 'Sent ' + date(o.requested_at!)}
                    </small>
                  </button>
                  {o.days_left !== null && (
                    <div className="grid gap-1 min-w-32">
                      <small>{o.days_left < 0 ? 'Overdue' : o.days_left + ' days left'}</small>
                      <progress aria-label={o.site} max={30} value={30 - o.days_left} />
                    </div>
                  )}
                  <button className="tr-btn compact" onClick={() => open(o.id)}>
                    Details →
                  </button>
                </div>
              ))
            )}
          </section>
        );
      })}
    </>
  );
}

export function Search({
  rows,
  open,
  start,
}: {
  rows: Organisation[];
  open: (id: string) => void;
  start: (id: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<{ query: string; ids: string[]; error?: boolean }>({
    query: '',
    ids: rows.map((o) => o.id),
  });
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const types = [...new Set(rows.map((o) => o.type))].sort();
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(
      () =>
        void demoApi
          .search(query, ctrl.signal)
          .then((ids) => setResult({ query, ids }))
          .catch(() => {
            if (!ctrl.signal.aborted) setResult({ query, ids: [], error: true });
          }),
      150,
    );
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [query, retry, rows]);
  const matches = result.ids.map((id) => rows.find((o) => o.id === id)!).filter(Boolean);
  const size = 8;
  return (
    <>
      <h4>Advanced search</h4>
      <p className="tr-sub">Filter the scanned accounts and export the matching records.</p>
      <form
        onSubmit={(e) => e.preventDefault()}
        onReset={() => {
          setQuery('');
          setPage(0);
        }}
        onChange={(e) => {
          const params = new URLSearchParams();
          new FormData(e.currentTarget).forEach((value, key) => {
            if (value) params.set(key, String(value));
          });
          setPage(0);
          setQuery(params.toString());
        }}
        className="grid grid-cols-2 lg:grid-cols-4 gap-3 tr-filters"
      >
        <label className="col-span-2">
          Name or domain
          <input type="search" name="q" maxLength={100} placeholder="Search organisations" />
        </label>
        <label>
          Type
          <select name="type">
            <option value="">All types</option>
            {types.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          Risk level
          <select name="level">
            <option value="">All levels</option>
            <option>high</option>
            <option>medium</option>
            <option>low</option>
          </select>
        </label>
        <label>
          Min score
          <input type="number" min={0} max={100} name="min_risk" placeholder="0" />
        </label>
        <label>
          Max score
          <input type="number" min={0} max={100} name="max_risk" placeholder="100" />
        </label>
        <label>
          Last email from
          <input type="date" name="seen_from" />
        </label>
        <label>
          Last email to
          <input type="date" name="seen_to" />
        </label>
        <label>
          Sort by
          <select name="sort">
            {Object.entries({
              risk: 'Risk',
              site: 'Name',
              type: 'Type',
              first_seen: 'First email',
              last_seen: 'Last email',
              emails: 'Emails',
            }).map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Order
          <select name="order">
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </label>
        <label>
          Status
          <select name="status">
            <option value="">All</option>
            <option value="todo">To start</option>
            <option value="pending">Pending</option>
            <option value="erased">Erased</option>
          </select>
        </label>
        <button className="tr-btn self-end" type="reset">
          Clear filters
        </button>
      </form>
      {query !== result.query ? (
        <p role="status">Searching…</p>
      ) : result.error ? (
        <p role="alert">
          Check your filters and{' '}
          <button className="tr-link" onClick={() => setRetry(retry + 1)}>
            retry
          </button>
          .
        </p>
      ) : (
        <>
          <div className="tr-tools my-5">
            <strong className="mr-auto">
              {matches.length} {matches.length === 1 ? 'result' : 'results'}
            </strong>
            {(['csv', 'json'] as const).map((f) => (
              <a key={f} className="tr-btn compact" download href={demoApi.exportUrl(f, query)}>
                Export {f.toUpperCase()}
              </a>
            ))}
          </div>
          {matches.length ? (
            <Sites rows={matches.slice(page * size, (page + 1) * size)} open={open} start={start} />
          ) : (
            <p>No organisations match these filters.</p>
          )}
          <Pager page={page} total={matches.length} size={size} onChange={setPage} />
        </>
      )}
    </>
  );
}

export function Notifications({
  items,
  read,
  busy,
}: {
  items: Notice[];
  read: (ids: string[]) => void;
  busy: boolean;
}) {
  const [seen, setSeen] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [page, setPage] = useState(0);
  const size = 10;
  const filtered = items.filter((n) => !!n.read_at === seen);
  const index = Math.min(page, Math.max(0, Math.ceil(filtered.length / size) - 1));
  const notices = filtered.slice(index * size, (index + 1) * size);
  const ids = notices.map((n) => n.id);
  function change(n: number) {
    setPage(n);
    setSelected([]);
  }
  function mark(group: string[]) {
    read(group);
    setSelected([]);
  }
  return (
    <>
      <h4>Notifications</h4>
      <div className="tr-tools my-5">
        {['Unread', 'Read'].map((tab, i) => (
          <button
            className="tr-btn"
            aria-pressed={seen === !!i}
            key={tab}
            onClick={() => {
              setSeen(!!i);
              change(0);
            }}
          >
            {tab} · {items.filter((n) => !!n.read_at === !!i).length}
          </button>
        ))}
      </div>
      {!seen && !!ids.length && (
        <div className="tr-tools my-4">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={selected.length === ids.length}
              onChange={(e) => setSelected(e.target.checked ? ids : [])}
            />{' '}
            Select page
          </label>
          <button
            className="tr-btn compact"
            disabled={busy || !selected.length}
            onClick={() => mark(selected)}
          >
            Mark selected as read
          </button>
        </div>
      )}
      {!ids.length && <p>No {seen ? 'read' : 'unread'} notifications.</p>}
      {notices.map((n) => (
        <div className="tr-event" key={n.id}>
          {!seen && (
            <input
              type="checkbox"
              aria-label={'Select ' + n.message}
              checked={selected.includes(n.id)}
              onChange={(e) =>
                setSelected(
                  e.target.checked ? [...selected, n.id] : selected.filter((id) => id !== n.id),
                )
              }
            />
          )}
          <div className="flex-1">
            <strong>{n.title}</strong>
            <p>{n.message}</p>
            <small>{new Date(n.created_at).toLocaleString('en-GB')}</small>
          </div>
          {!seen && (
            <button className="tr-btn compact" disabled={busy} onClick={() => mark([n.id])}>
              Mark read
            </button>
          )}
        </div>
      ))}
      <Pager size={size} page={index} total={filtered.length} onChange={change} />
    </>
  );
}
