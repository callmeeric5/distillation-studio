import type { Organisation } from '../api/transcendence';

export function Risk({ org }: { org: Organisation }) {
  return (
    <span className={'tr-risk ' + org.level}>
      {org.risk} <span>{org.level}</span>
    </span>
  );
}

export function Tracking({ org }: { org: Organisation }) {
  if (org.status === 'erased') return <span className="low">Erased</span>;
  if (org.days_left === null) return <span>To start</span>;
  const days = org.days_left;
  return (
    <div className="grid gap-1">
      <span className={days < 0 ? 'high' : ''}>{days < 0 ? 'Overdue' : days + ' days left'}</span>
      <progress aria-label="Request progress" value={Math.min(30, 30 - days)} max="30" />
    </div>
  );
}

export function Sites({
  rows,
  open,
  start,
}: {
  rows: Organisation[];
  open: (id: string) => void;
  start: (id: string) => void;
}) {
  return (
    <div className="tr-sites">
      <div className="tr-row tr-label">
        <span>Organisation</span>
        <span>Type</span>
        <span>Risk</span>
        <span>Status</span>
      </div>
      {rows.map((o) => (
        <div key={o.id} className="tr-row">
          <button className="tr-link text-left min-w-0" onClick={() => open(o.id)}>
            {o.site}
            <small>{o.domain}</small>
          </button>
          <span className="capitalize">{o.type}</span>
          <Risk org={o} />
          {o.status === 'todo' ? (
            <button
              className="tr-btn compact"
              aria-label={'Start request for ' + o.site}
              onClick={() => start(o.id)}
            >
              Start →
            </button>
          ) : (
            <button className="text-left" onClick={() => start(o.id)}>
              <Tracking org={o} />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export function Pager({
  page,
  total,
  size,
  onChange,
}: {
  page: number;
  total: number;
  size: number;
  onChange: (page: number) => void;
}) {
  return (
    total > size && (
      <div className="tr-tools mt-5">
        <button className="tr-btn" disabled={page === 0} onClick={() => onChange(page - 1)}>
          Previous
        </button>
        <span>
          {page * size + 1}–{Math.min((page + 1) * size, total)} of {total}
        </span>
        <button
          className="tr-btn"
          disabled={(page + 1) * size >= total}
          onClick={() => onChange(page + 1)}
        >
          Next
        </button>
      </div>
    )
  );
}
