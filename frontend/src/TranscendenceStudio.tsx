import { useCallback, useEffect, useRef, useState } from 'react';
import type { Project } from './types/projects';
import { CollapsibleDescription } from './components/CollapsibleDescription';
import { demoApi, ExpiredDemo, type Scenario, type Snapshot, type Letter } from './api/transcendence';
import { Detail } from './transcendence/Detail';
import { Orbit } from './transcendence/Orbit';
import { Dashboard, Notifications, Requests, Search } from './transcendence/Reports';
import { Sites } from './transcendence/shared';
import './transcendence/studio.css';

const pages = ['Dossier', 'Orbit', 'Erasure requests', 'Dashboard', 'Advanced search', 'Notifications'];
const scenarios = {
  everyday: ['Everyday User', 'Shopping, subscriptions and social accounts.'],
  hoarder: ['Digital Hoarder', 'Years of sign-ups and one overdue request.'],
  private: ['Privacy Conscious', 'A smaller footprint with an erasure already recorded.'],
};
const choices = Object.keys(scenarios) as Scenario[];

export function TranscendenceStudio({ project, onBack }: { project: Project; onBack: () => void }) {
  const [page, setPage] = useState(0);
  const [scenario, setScenario] = useState<Scenario>('everyday');
  const [data, setData] = useState<Snapshot | null>(null);
  const [detail, setDetail] = useState<{ id: string; request: boolean } | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Letter>>({});
  const [pending, setPending] = useState('Opening demo…');
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [collapsed, setCollapsed] = useState(false);
  const search = useRef<HTMLInputElement>(null);
  const menu = useRef<HTMLDialogElement>(null);
  const work = useRef<HTMLDivElement>(null);
  const busy = !!pending;
  const unread = data?.notifications.filter((n) => !n.read_at).length ?? 0;
  const rows = data?.organisations ?? [];
  const pendingCount = rows.filter((o) => o.status === 'pending').length;
  const org = rows.find((o) => o.id === detail?.id);

  function reveal() {
    menu.current?.close();
    const panel = work.current;
    if (panel) panel.scrollIntoView({ block: 'start' });
  }
  const go = useCallback((index: number) => {
    setPage(index);
    setDetail(null);
    setQuery('');
    reveal();
  }, []);
  function open(id: string, request = false) {
    setDetail({ id, request });
    reveal();
  }
  function start(id: string) {
    open(id, true);
  }
  function clear() {
    setData(null);
    setDrafts({});
    go(0);
  }
  async function run(label: string, action: () => Promise<void>) {
    if (busy) return;
    setPending(label);
    setError('');
    try {
      await action();
    } catch (e) {
      if (e instanceof ExpiredDemo) clear();
      setError(e instanceof Error ? e.message : 'Please try again.');
    } finally {
      setPending('');
    }
  }
  function scan(next: Scenario) {
    if (data && !window.confirm('Replace this demo and its request history with a fresh inbox?')) return;
    menu.current?.close();
    void run('Scanning demo inbox…', async () => {
      const result = await demoApi.scan(next);
      setDrafts({});
      go(data ? 0 : page);
      setScenario(next);
      setData(result);
    });
  }
  function reset() {
    if (!window.confirm('Clear this demo, including all requests and notifications?')) return;
    void run('Resetting…', async () => {
      await demoApi.reset();
      clear();
    });
  }
  useEffect(() => {
    let active = true;
    demoApi
      .session()
      .then((result) => {
        if (active && result) {
          setData(result);
          setScenario(result.scenario);
        }
      })
      .catch(() => {
        if (active) setError('Could not restore this demo. Try scanning an inbox.');
      })
      .finally(() => {
        if (active) setPending('');
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        e.defaultPrevented ||
        (e.target instanceof HTMLElement && e.target.closest('input,textarea,select,[contenteditable]'))
      )
        return;
      if (e.key === '/') {
        e.preventDefault();
        setCollapsed(false);
        if (window.matchMedia('(max-width: 767px)').matches) menu.current?.showModal();
        requestAnimationFrame(() => {
          if (menu.current?.open) menu.current.querySelector('input')?.focus();
          else search.current?.focus();
        });
      }
      if (e.key === '[') setCollapsed((v) => !v);
      if (/^[1-6]$/.test(e.key)) go(Number(e.key) - 1);
    }
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [go]);
  function nav(mobile: boolean) {
    const mini = !mobile && collapsed;
    const matches = pages.filter((label) => label.toLowerCase().includes(query.toLowerCase()));
    return (
      <nav className="tr-nav" aria-label="Transcendence pages">
        <div className="tr-tools justify-between">
          {!mini && <span className="tr-label">Demo inbox</span>}
          <button
            className="tr-toggle"
            aria-label={mobile ? 'Close menu' : mini ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => (mobile ? menu.current?.close() : setCollapsed(!collapsed))}
          >
            {mobile ? '×' : mini ? '»' : '«'}
          </button>
        </div>
        {!mini && (
          <input
            ref={mobile ? undefined : search}
            type="search"
            aria-label="Search pages"
            placeholder="Search pages      /"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && matches.length) go(pages.indexOf(matches[0]));
            }}
          />
        )}
        <div className="grid gap-1">
          {pages.map(
            (label, i) =>
              (mini || matches.includes(label)) && (
                <button
                  key={label}
                  title={label}
                  aria-label={label}
                  aria-current={page === i ? 'page' : undefined}
                  className="tr-page"
                  onClick={() => go(i)}
                >
                  <span className="font-mono text-xs">0{i + 1}</span>
                  {!mini && label}
                  {i === 5 && !!unread && <span className="tr-badge">{unread}</span>}
                </button>
              ),
          )}
          {!matches.length && !mini && <span>No matching pages.</span>}
        </div>
        {!mini && data && (
          <div className="grid gap-3 mt-4">
            <label className="grid gap-2">
              <span className="tr-label">Scenario</span>
              <select
                value={scenario}
                disabled={busy}
                onChange={(e) => scan(e.target.value as Scenario)}
              >
                {choices.map((s) => (
                  <option value={s} key={s}>
                    {scenarios[s][0]}
                  </option>
                ))}
              </select>
            </label>
            <button className="tr-btn" disabled={busy} onClick={reset}>
              Reset demo
            </button>
            <small>Session clears after 24 hours.</small>
          </div>
        )}
      </nav>
    );
  }
  const listProps = { rows, open, start };
  return (
    <article className="grid gap-6 min-w-0 text-[var(--page-ink)]">
      <header className="border-b border-[#ece8dc] pb-6">
        <button
          className="rounded-lg border border-[#e8e3d6] bg-[#fffdf8] px-4 py-2 text-sm font-semibold"
          onClick={onBack}
        >
          ← Back to gallery
        </button>
        <p className="mt-5 text-sm font-semibold text-[#c96442]">Digital privacy · Interactive demo</p>
        <h3 className="mt-2 font-serif text-4xl sm:text-5xl">Transcendence</h3>
        <CollapsibleDescription
          className="mt-4 max-w-3xl"
          previewText={project.description}
          fullText={project.fullDescription ?? project.description}
        />
      </header>
      <div className="tr-studio" ref={work}>
        <div className={'tr-rail ' + (collapsed ? 'mini' : '')}>{nav(false)}</div>
        <dialog
          ref={menu}
          aria-label="Demo navigation"
          className="tr-dialog"
          onClose={() => setQuery('')}
        >
          {nav(true)}
        </dialog>
        <div className="min-w-0 flex-1">
          <div className="tr-strip">
            <button className="md:hidden tr-btn compact" onClick={() => menu.current?.showModal()}>
              ☰ Menu
            </button>
            <span>{data ? scenarios[data.scenario][0] : 'Demo mode'}</span>
            <span className="ml-auto">
              {data ? data.messages + ' simulated emails' : 'No sign-in required'}
            </span>
          </div>
          <div className="tr-panel">
            {pending && (
              <p role="status" className="tr-sub">
                {pending}
              </p>
            )}
            {error && (
              <p role="alert" className="high mb-4">
                {error}
              </p>
            )}
            {!data ? (
              <>
                <div className="tr-intro">
                  <div>
                    <h4>{page === 0 ? 'Scan a sample inbox' : 'Scan to open ' + pages[page]}</h4>
                    <p className="tr-sub">
                      Choose a fictional mailbox to see which organisations appear in its email headers.
                      Your own inbox stays private.
                    </p>
                  </div>
                  <img src={project.coverImage} alt="" className="rounded-xl" />
                </div>
                <div className="grid gap-3 my-6">
                  {choices.map((s) => (
                    <label key={s} className="tr-option">
                      <input
                        type="radio"
                        name="inbox"
                        checked={scenario === s}
                        disabled={busy}
                        onChange={() => setScenario(s)}
                      />
                      <span>
                        <strong>{scenarios[s][0]}</strong>
                        <small>{scenarios[s][1]}</small>
                      </span>
                    </label>
                  ))}
                </div>
                <button disabled={busy} className="tr-btn primary" onClick={() => scan(scenario)}>
                  Scan demo inbox →
                </button>
              </>
            ) : (
              <>
                {page === 4 && (
                  <div hidden={!!detail}>
                    <Search {...listProps} />
                  </div>
                )}
                {org && detail ? (
                  <>
                    <button className="tr-link mb-5" onClick={() => go(page)}>
                      ← {pages[page]}
                    </button>
                    <Detail
                      key={org.id}
                      org={org}
                      letter={drafts[org.id]}
                      request={detail.request}
                      busy={busy}
                      show={(request) => open(org.id, request)}
                      draft={() =>
                        void run('Drafting with Qwen…', async () => {
                          const letter = await demoApi.draft(org.id);
                          setDrafts((prev) => ({ ...prev, [org.id]: letter }));
                          setData(await demoApi.session());
                        })
                      }
                      track={(action) =>
                        void run('Saving…', async () => setData(await demoApi.track(org.id, action)))
                      }
                    />
                  </>
                ) : (
                  <>
                    {page === 0 && (
                      <>
                        <h4>Your dossier</h4>
                        <p className="tr-sub">
                          {rows.length} organisations found · {pendingCount}{' '}
                          {pendingCount === 1 ? 'request' : 'requests'} in progress
                        </p>
                        <Sites {...listProps} />
                      </>
                    )}
                    {page === 1 && <Orbit rows={rows} open={open} />}
                    {page === 2 && <Requests {...listProps} />}
                    {page === 3 && <Dashboard summary={data.summary} open={open} />}

                    {page === 5 && (
                      <Notifications
                        items={data.notifications}
                        busy={busy}
                        read={(ids) =>
                          void run('Updating…', async () => setData(await demoApi.read(ids)))
                        }
                      />
                    )}
                  </>
                )}
              </>
            )}
          </div>
        </div>
      </div>
      <small className="text-[#6f6a5f]">
        42 Paris team project by Yassmine Abdallah, François Laumond, Morgane Simon-Provo and Zihang
        Wang. Deletion links from JustDeleteMe.
      </small>
    </article>
  );
}
