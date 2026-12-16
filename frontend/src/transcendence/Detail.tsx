import { useState } from 'react';
import type { Organisation, Letter } from '../api/transcendence';
import { Risk, Tracking } from './shared';
import { date, signals } from './format';

export function Detail({
  org,
  letter,
  request,
  busy,
  show,
  draft,
  track,
}: {
  org: Organisation;
  letter?: Letter;
  request: boolean;
  busy: boolean;
  show: (request: boolean) => void;
  draft: () => void;
  track: (action: 'request' | 'erased') => void;
}) {
  const [copy, setCopy] = useState('Copy letter');
  async function copyLetter() {
    if (!letter) return;
    try {
      await navigator.clipboard.writeText(letter.subject + '\n\n' + letter.body);
      setCopy('Copied');
    } catch {
      setCopy('Select and copy the text below');
    }
  }
  return (
    <>
      <h4>{org.site}</h4>
      <p className="tr-sub">
        {org.domain} · {org.type}
      </p>
      <div className="grid gap-4 grid-cols-2 tr-box">
        <div>
          <small>Risk score</small>
          <Risk org={org} />
          <progress className="mt-2" aria-label="Risk score" max="100" value={org.risk} />
        </div>
        <div>
          <small>Erasure request</small>
          <Tracking org={org} />
          {org.requested_at && <small>Sent {date(org.requested_at)}</small>}
          {org.erased_at && <small>Erased {date(org.erased_at)}</small>}
        </div>
      </div>
      {!request ? (
        <div className="grid gap-6 my-7">
          <section>
            <h5>Estimated data types</h5>
            <p className="capitalize">{org.found.join(' · ')}</p>
            <small>Estimated from the organisation category, not verified account records.</small>
          </section>
          <section>
            <h5>Inbox evidence</h5>
            <p>
              {org.emails} messages from {date(org.first_seen)} to {date(org.last_seen)}
            </p>
            <p>
              {org.signals.map((s) => signals[s]).join(' · ')}
              {org.marketing ? ' · Marketing emails' : ''}
            </p>
          </section>
          <section>
            <h5>Deletion link</h5>
            {org.deletion_url ? (
              <>
                <a
                  className="tr-link break-all"
                  target="_blank"
                  rel="noopener noreferrer"
                  href={org.deletion_url}
                >
                  {org.deletion_url} ↗
                </a>
                <small>External site from JustDeleteMe. Actions there affect real accounts.</small>
              </>
            ) : (
              <p>No deletion page in the dataset. Use the letter instead.</p>
            )}
          </section>
          <div>
            <button className="tr-btn primary" onClick={() => show(true)}>
              {org.status === 'todo' ? 'Start erasure request' : 'View request'} →
            </button>
          </div>
        </div>
      ) : (
        <section className="grid gap-4 my-7">
          <div className="tr-tools">
            <h5 className="mr-auto">GDPR erasure request</h5>
            <button className="tr-link" onClick={() => show(false)}>
              Organisation details
            </button>
          </div>
          <p>
            Prepare a French letter from Camille Martin, our fictional account holder. Only the demo
            status changes when you mark it as sent.
          </p>
          {letter ? (
            <div className="tr-box grid gap-4">
              <div className="tr-tools justify-between">
                <strong>
                  {letter.generated_by === 'llm' ? 'Qwen · constrained wording' : 'Template fallback'}
                </strong>
                <button className="tr-btn compact" onClick={copyLetter}>
                  {copy}
                </button>
              </div>
              {letter.generated_by === 'template' && (
                <small>
                  Qwen was unavailable or its output did not pass validation. This draft uses the project
                  template.
                </small>
              )}
              <div lang="fr">
                <strong>{letter.subject}</strong>
                <p className="mt-4 whitespace-pre-line leading-6">{letter.body}</p>
              </div>
            </div>
          ) : (
            <div>
              <button disabled={busy} className="tr-btn primary" onClick={draft}>
                {busy ? 'Preparing…' : 'Draft letter with Qwen'}
              </button>
            </div>
          )}
        </section>
      )}
      <div className="tr-tools">
        {request && org.status === 'todo' && (
          <button className="tr-btn" disabled={busy || !letter} onClick={() => track('request')}>
            Mark as sent
          </button>
        )}
        {org.status === 'pending' && (
          <button className="tr-btn" disabled={busy} onClick={() => track('erased')}>
            Mark as erased
          </button>
        )}
      </div>
    </>
  );
}
