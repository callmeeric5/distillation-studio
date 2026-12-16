import { useState } from 'react';
import type { Organisation, Level as RiskLevel } from '../api/transcendence';
import { Risk, Tracking } from './shared';

// Adapted from the original OrbitPage. The server supplies each risk band.
const SIZE = 440;
const CENTER = SIZE / 2;
const LEVELS: RiskLevel[] = ['high', 'medium', 'low'];
const ZONES: Record<RiskLevel, number> = { high: 105, medium: 163, low: 215 };
const BANDS: Record<RiskLevel, [number, number]> = {
  high: [46, 90],
  medium: [122, 150],
  low: [176, 204],
};
const LABEL_GAP = (70 * Math.PI) / 180;
const SPAN = 2 * Math.PI - LABEL_GAP;
const MAX_DOT = 11;
const MIN_DOT = 3;
const DOT_GAP = 8;

type Placed = {
  org: Organisation;
  x: number;
  y: number;
  r: number;
};

function capacity(radius: number, dot: number): number {
  return Math.floor((SPAN * radius) / (2 * dot + DOT_GAP));
}

function maxTracks(level: RiskLevel, dot: number): number {
  const [inner, outer] = BANDS[level];
  return Math.floor((outer - inner) / (2 * dot + DOT_GAP)) + 1;
}

function trackRadii(level: RiskLevel, count: number): number[] {
  const [inner, outer] = BANDS[level];
  if (count === 1) return [(inner + outer) / 2];
  return Array.from({ length: count }, (_, i) => inner + ((outer - inner) * i) / (count - 1));
}

function total(radii: number[], dot: number): number {
  return radii.reduce((sum, radius) => sum + capacity(radius, dot), 0);
}

function fitDot(counts: Record<RiskLevel, number>): number {
  for (let dot = MAX_DOT; dot > MIN_DOT; dot -= 0.5) {
    if (LEVELS.every((level) => total(trackRadii(level, maxTracks(level, dot)), dot) >= counts[level]))
      return dot;
  }
  return MIN_DOT;
}

function tracksFor(level: RiskLevel, n: number, dot: number): number[] {
  const most = maxTracks(level, dot);
  for (let k = 1; k < most; k += 1) {
    const radii = trackRadii(level, k);
    if (total(radii, dot) >= n) return radii;
  }
  return trackRadii(level, most);
}

function split(n: number, radii: number[], dot: number): number[] {
  const sum = radii.reduce((a, b) => a + b, 0);
  const counts = radii.map((radius) => Math.min(capacity(radius, dot), Math.floor((n * radius) / sum)));
  let left = n - counts.reduce((a, b) => a + b, 0);
  while (left > 0) {
    let best = -1;
    radii.forEach((radius, i) => {
      const spare = capacity(radius, dot) - counts[i];
      if (spare > 0 && (best === -1 || spare > capacity(radii[best], dot) - counts[best])) best = i;
    });
    if (best === -1) best = radii.length - 1;
    counts[best] += 1;
    left -= 1;
  }
  return counts;
}

function placeOnOrbits(orgs: Organisation[]): Placed[] {
  const byLevel: Record<RiskLevel, Organisation[]> = { high: [], medium: [], low: [] };
  for (const org of orgs) byLevel[org.level].push(org);

  const dot = fitDot({
    high: byLevel.high.length,
    medium: byLevel.medium.length,
    low: byLevel.low.length,
  });

  return LEVELS.flatMap((level) => {
    const onRing = [...byLevel[level]].sort((a, b) => b.risk - a.risk);
    const radii = tracksFor(level, onRing.length, dot);
    const counts = split(onRing.length, radii, dot);
    let next = 0;

    return radii.flatMap((radius, track) =>
      onRing.slice(next, (next += counts[track])).map((org, index) => {
        const share = (index + ((track * 0.37) % 1)) / counts[track];
        const angle = -Math.PI / 2 + LABEL_GAP / 2 + share * SPAN;
        return {
          org,
          x: CENTER + radius * Math.cos(angle),
          y: CENTER + radius * Math.sin(angle),
          r: dot,
        };
      }),
    );
  });
}

export function Orbit({ rows, open }: { rows: Organisation[]; open: (id: string) => void }) {
  const [selected, setSelected] = useState(rows[0].id);
  const [hover, setHover] = useState('');
  const [query, setQuery] = useState('');
  const current = rows.find((o) => o.id === selected)!;
  const filtered = rows.filter((o) =>
    (o.site + ' ' + o.domain).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const placed = placeOnOrbits(rows);
  return (
    <>
      <h4>Orbit</h4>
      <p className="tr-sub">
        Higher risks sit closer to you. Select a dot to inspect an organisation. A ring tracks a pending
        request.
      </p>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_15rem]">
        <div>
          <svg
            role="group"
            aria-label="Risk orbits"
            viewBox="-8 -8 456 456"
            className="w-full max-w-[540px] mx-auto"
          >
            {[...LEVELS].reverse().map((level) => (
              <g key={level} className={level}>
                <circle
                  cx={CENTER}
                  cy={CENTER}
                  r={ZONES[level]}
                  stroke="currentColor"
                  strokeOpacity=".5"
                  fill="currentColor"
                  fillOpacity=".095"
                />
                <text
                  x={CENTER}
                  y={CENTER - ZONES[level] + 18}
                  textAnchor="middle"
                  fill="currentColor"
                  className="font-mono text-[11px] uppercase tracking-widest"
                >
                  {level}
                </text>
              </g>
            ))}
            <circle cx={CENTER} cy={CENTER} r={28} fill="currentColor" />
            <text
              x={CENTER}
              y={CENTER + 4}
              textAnchor="middle"
              fill="var(--paper)"
              className="text-xs font-semibold"
            >
              YOU
            </text>
            {placed.map(({ org, x, y, r }) => {
              const active = selected === org.id;
              const left = org.days_left;
              return (
                <g
                  key={org.id}
                  role="button"
                  aria-label={org.site + ', risk ' + org.risk + ', ' + org.status}
                  aria-pressed={active}
                  tabIndex={0}
                  className="cursor-pointer"
                  transform={`translate(${x} ${y})`}
                  onClick={() => setSelected(org.id)}
                  onMouseEnter={() => setHover(org.id)}
                  onMouseLeave={() => setHover('')}
                  onFocus={() => setHover(org.id)}
                  onBlur={() => setHover('')}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      setSelected(org.id);
                    }
                  }}
                >
                  <circle r={r + 8} fill="transparent" />
                  {(active || hover === org.id) && (
                    <circle
                      r={r + 6}
                      fill="none"
                      stroke="currentColor"
                      strokeDasharray={active ? '' : '3 3'}
                    />
                  )}
                  <circle
                    r={r}
                    fill={active ? 'var(--rust)' : 'var(--paper)'}
                    stroke="currentColor"
                    strokeWidth="1.7"
                  />
                  {left !== null && (
                    <>
                      <circle r={r / 2} fill="currentColor" />
                      <circle
                        r={r + 3}
                        transform="rotate(-90)"
                        pathLength="30"
                        fill="none"
                        stroke="var(--rust)"
                        strokeWidth="3"
                        strokeDasharray={Math.min(30, 30 - left) + ' 30'}
                      />
                    </>
                  )}
                  {org.status === 'erased' && (
                    <path d="M-5 0l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="2" />
                  )}
                </g>
              );
            })}
            {placed
              .filter((p) => rows.length <= 14 || p.org.id === (hover || selected))
              .map(({ org, x, y, r }) => {
                const active = org.id === (hover || selected);
                const side = Math.abs(x - CENTER) < 30 || x > 340 || x < 100 ? 0 : x > CENTER ? 1 : -1;
                return (
                  <text
                    key={org.id}
                    x={Math.max(58, Math.min(382, x + side * (r + 8)))}
                    y={y + (side ? 4 : y < CENTER ? -22 : 30)}
                    textAnchor={side > 0 ? 'start' : side < 0 ? 'end' : 'middle'}
                    stroke="var(--paper)"
                    fill={active ? 'var(--rust)' : 'currentColor'}
                    paintOrder="stroke"
                    strokeWidth="4"
                    className={
                      active
                        ? 'pointer-events-none font-semibold text-[13px]'
                        : 'pointer-events-none text-[11px]'
                    }
                  >
                    {org.site.split(' / ')[0]}
                  </text>
                );
              })}
          </svg>
          <div className="flex justify-center gap-4 text-xs">
            <span>○ To start</span>
            <span>◉ Pending</span>
            <span>✓ Erased</span>
          </div>
        </div>
        <div className="grid gap-3">
          <div className="tr-box grid gap-3" aria-live="polite">
            <div>
              <strong>{current.site}</strong>
              <small>{current.domain}</small>
            </div>
            <Risk org={current} />
            <Tracking org={current} />
            <span>{current.found.join(' · ')}</span>
            <button className="tr-link text-left" onClick={() => open(current.id)}>
              Open dossier →
            </button>
          </div>
          <input
            aria-label="Find a node"
            placeholder="Find an organisation"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <div className="max-h-52 overflow-y-auto">
            {filtered.map((o) => (
              <button
                key={o.id}
                aria-pressed={o.id === selected}
                className="tr-choice"
                onClick={() => setSelected(o.id)}
              >
                {o.site} <span>{o.risk}</span>
              </button>
            ))}
            {!filtered.length && <p>No matches</p>}
          </div>
        </div>
      </div>
    </>
  );
}
