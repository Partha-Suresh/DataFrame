import * as React from 'react';
import baselineCsv from '../clean/stage2_multiobjective_ranking.csv?raw';
import './news-dashboard.css';

type Profile = 'balanced' | 'green_hyperscale' | 'cost_optimized' | 'market_first';
type CsvRow = Record<string, string>;
type NewsEvent = {
  event_id: string;
  state_id: string;
  state_name: string;
  city: string;
  project_name: string;
  event_type: string;
  stage: string;
  impact: -1 | 0 | 1;
  confidence: number;
  published_at: string;
  title: string;
  summary: string;
  source_urls: string[];
};
type UpdateStatus = { state: 'idle' | 'running' | 'complete' | 'failed'; started_at: string | null; finished_at: string | null; error: string | null };
type DashboardData = { baseline: CsvRow[]; news: CsvRow[]; events: NewsEvent[]; as_of: string | null; status: UpdateStatus };
type StateRow = { id: string; name: string; region: string; baseline: CsvRow; news?: CsvRow };

const profileLabels: Record<Profile, string> = {
  balanced: 'Balanced',
  green_hyperscale: 'Green hyperscale',
  cost_optimized: 'Cost optimized',
  market_first: 'Market first'
};
const criteria = [
  ['score_grid', 'Grid capacity'],
  ['score_renewable', 'Renewables'],
  ['score_water', 'Water'],
  ['score_land_affordability', 'Land affordability'],
  ['score_ecosystem', 'Digital ecosystem']
] as const;

function parseCsv(text: string): CsvRow[] {
  const records: string[][] = [];
  let record: string[] = [];
  let value = '';
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (char === '"') {
      if (quoted && text[i + 1] === '"') { value += '"'; i += 1; }
      else quoted = !quoted;
    } else if (char === ',' && !quoted) {
      record.push(value); value = '';
    } else if ((char === '\n' || char === '\r') && !quoted) {
      if (char === '\r' && text[i + 1] === '\n') i += 1;
      record.push(value); value = '';
      if (record.some(Boolean)) records.push(record);
      record = [];
    } else value += char;
  }
  record.push(value);
  if (record.some(Boolean)) records.push(record);
  const [head = [], ...rows] = records;
  return rows.map(row => Object.fromEntries(head.map((key, index) => [key.trim(), row[index]?.trim() ?? ''])));
}

const bundledNewsCsv = import.meta.glob<string>('../data/news/state_news_rankings.csv', { eager: true, query: '?raw', import: 'default' });
const bundledEvents = import.meta.glob<{ as_of: string; events: NewsEvent[] }>('../data/news/events.json', { eager: true, import: 'default' });
const snapshotNews = Object.values(bundledNewsCsv)[0];
const snapshotEvents = Object.values(bundledEvents)[0];
const snapshot: DashboardData = {
  baseline: parseCsv(baselineCsv),
  news: snapshotNews ? parseCsv(snapshotNews) : [],
  events: snapshotEvents?.events ?? [],
  as_of: snapshotEvents?.as_of ?? null,
  status: { state: 'idle', started_at: null, finished_at: null, error: null }
};

function number(value: string | undefined): number { return Number(value ?? 0) || 0; }
function score(value: number): string { return value.toFixed(3); }
function baseScore(row: StateRow, profile: Profile): number { return number(row.baseline[`topsis_${profile}`]); }
function baseRank(row: StateRow, profile: Profile): number { return number(row.baseline[`rank_${profile}`]); }
function newsScore(row: StateRow, profile: Profile): number | null { return row.news ? number(row.news[`updated_${profile}_score`]) : null; }
function newsRank(row: StateRow, profile: Profile): number | null { return row.news ? number(row.news[`updated_${profile}_rank`]) : null; }
function move(row: StateRow, profile: Profile): number | null { const rank = newsRank(row, profile); return rank === null ? null : baseRank(row, profile) - rank; }
function eventTone(impact: number): string { return impact > 0 ? 'positive' : impact < 0 ? 'negative' : 'neutral'; }
function formatDate(value: string | null): string {
  if (!value) return 'Not fetched yet';
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
}
function safeSource(url: string): string | null {
  try { const parsed = new URL(url); return parsed.protocol === 'https:' ? url : null; }
  catch { return null; }
}

function explainMovement(row: StateRow, rows: StateRow[], events: NewsEvent[], profile: Profile, hasNews: boolean): string {
  if (!hasNews) return 'The news integrated ranking has not been generated yet.';
  const original = baseRank(row, profile);
  const updated = newsRank(row, profile);
  if (updated === null) return 'This state has no news integrated result yet.';
  const ownEvents = events.filter(event => event.state_id === row.id);
  const momentum = score(number(row.news?.news_momentum));
  const evidence = ownEvents.length
    ? `${ownEvents.length} retained development${ownEvents.length === 1 ? '' : 's'} contribute to its ${momentum} news momentum.`
    : 'No retained state-specific development changed its neutral 0.500 news momentum.';
  if (original === updated) return `Rank held at #${original}. ${evidence}`;
  const gained = original > updated;
  const peers = rows.filter(peer => peer.id !== row.id && newsRank(peer, profile) !== null &&
    (gained
      ? baseRank(peer, profile) < original && newsRank(peer, profile)! > updated
      : baseRank(peer, profile) > original && newsRank(peer, profile)! < updated));
  const peerText = peers.length ? `${gained ? 'It passed' : 'It was passed by'} ${peers.map(peer => peer.name).join(', ')}.` : '';
  return `Moved from #${original} to #${updated} in the six-criterion ranking. ${peerText} ${evidence}`.trim();
}

function Movement({ value }: { value: number | null }) {
  if (value === null) return <span className="nd-muted">—</span>;
  return <span className={`nd-movement ${value > 0 ? 'up' : value < 0 ? 'down' : 'flat'}`}>
    {value > 0 ? `↑ ${value}` : value < 0 ? `↓ ${Math.abs(value)}` : '—'}
  </span>;
}

function ScoreComparison({ rows, profile }: { rows: StateRow[]; profile: Profile }) {
  const leaders = [...rows].sort((a, b) => baseRank(a, profile) - baseRank(b, profile)).slice(0, 10);
  return <div className="nd-score-chart" role="img" aria-label="Original and news integrated TOPSIS scores for the top ten original states">
    {leaders.map(row => <div className="nd-score-row" key={row.id} data-state-id={row.id}>
      <div className="nd-score-label"><span>{row.name}</span><strong>{score(baseScore(row, profile))}<span className="nd-split"> / </span>{newsScore(row, profile) === null ? '—' : score(newsScore(row, profile)!)}</strong></div>
      <div className="nd-score-bars">
        <div className="nd-score-track"><div className="nd-score-fill original" style={{ width: `${baseScore(row, profile) * 100}%` }} /></div>
        <div className="nd-score-track"><div className="nd-score-fill integrated" style={{ width: `${(newsScore(row, profile) ?? 0) * 100}%` }} /></div>
      </div>
    </div>)}
    <div className="nd-chart-scale"><span>0</span><span>0.25</span><span>0.5</span><span>0.75</span><span>1.0</span></div>
  </div>;
}

function RankMovement({ rows, profile }: { rows: StateRow[]; profile: Profile }) {
  const changed = rows.filter(row => move(row, profile) !== null && move(row, profile) !== 0)
    .sort((a, b) => Math.abs(move(b, profile)!) - Math.abs(move(a, profile)!)).slice(0, 8);
  if (!changed.length) return <p className="nd-empty-small">No rank changes in this profile. Scores may still have changed.</p>;
  return <div className="nd-rank-chart" role="img" aria-label="States with ranking movement, original position compared with news integrated position">
    {changed.map(row => {
      const original = baseRank(row, profile);
      const updated = newsRank(row, profile)!;
      const left = ((Math.min(original, updated) - 1) / 25) * 100;
      const width = (Math.abs(original - updated) / 25) * 100;
      return <div className="nd-rank-row" key={row.id} data-state-id={row.id}>
        <span className="nd-rank-name">{row.name}</span>
        <div className="nd-rank-track">
          <span className="nd-rank-connector" style={{ left: `${left}%`, width: `${width}%` }} />
          <span className="nd-rank-point original" style={{ left: `${((original - 1) / 25) * 100}%` }} title={`Original rank ${original}`} />
          <span className="nd-rank-point integrated" style={{ left: `${((updated - 1) / 25) * 100}%` }} title={`News rank ${updated}`} />
        </div>
        <Movement value={move(row, profile)} />
      </div>;
    })}
    <div className="nd-rank-axis"><span>1st</span><span>13th</span><span>26th</span></div>
  </div>;
}

function EventCard({ event, compact = false }: { event: NewsEvent; compact?: boolean }) {
  const primaryUrl = event.source_urls.map(safeSource).find(Boolean);
  const sources = event.source_urls.map(safeSource).filter((url): url is string => Boolean(url));
  return <article className={`nd-event ${compact ? 'compact' : ''}`} data-event-id={event.event_id} data-state-id={event.state_id}>
    <div className="nd-event-top"><span className={`nd-impact ${eventTone(event.impact)}`}>{event.impact > 0 ? 'Positive' : event.impact < 0 ? 'Negative' : 'Neutral'}</span><span>{event.state_name}{event.city ? ` · ${event.city}` : ''}</span><time dateTime={event.published_at}>{formatDate(event.published_at)}</time></div>
    <h4>{primaryUrl ? <a href={primaryUrl} target="_blank" rel="noopener noreferrer">{event.title}</a> : event.title}</h4>
    <p>{event.summary}</p>
    <div className="nd-event-meta"><span>{event.stage.replaceAll('_', ' ')}</span><span>{Math.round(event.confidence * 100)}% confidence</span><span>{event.source_urls.length} source{event.source_urls.length === 1 ? '' : 's'}</span></div>
    <div className="nd-source-links">{sources.map((url, index) => <a href={url} key={url} target="_blank" rel="noopener noreferrer">Source {index + 1}</a>)}</div>
  </article>;
}

export default function NewsRankingDashboard() {
  const [data, setData] = React.useState<DashboardData>(snapshot);
  const [apiAvailable, setApiAvailable] = React.useState(false);
  const [profile, setProfile] = React.useState<Profile>('balanced');
  const [search, setSearch] = React.useState('');
  const [selectedId, setSelectedId] = React.useState('IN-TN');
  const [requesting, setRequesting] = React.useState(false);
  const [requestError, setRequestError] = React.useState<string | null>(null);

  const refresh = React.useCallback(async () => {
    try {
      const response = await fetch('/api/dashboard', { cache: 'no-store' });
      if (!response.ok) throw new Error('Local API unavailable');
      const payload = await response.json() as DashboardData;
      if (!Array.isArray(payload.baseline) || !Array.isArray(payload.news) || !Array.isArray(payload.events)) throw new Error('Invalid dashboard data');
      setData(payload);
      setApiAvailable(true);
    } catch { setApiAvailable(false); }
  }, []);

  React.useEffect(() => { void refresh(); }, [refresh]);
  React.useEffect(() => {
    if (data.status.state !== 'running') return;
    const timer = window.setInterval(() => { void refresh(); }, 3000);
    return () => window.clearInterval(timer);
  }, [data.status.state, refresh]);

  const rows = React.useMemo(() => {
    const newsByState = new Map(data.news.map(row => [row.state_id, row]));
    return data.baseline.map(row => ({ id: row.state_id, name: row.state_name, region: row.region, baseline: row, news: newsByState.get(row.state_id) }));
  }, [data]);
  const filtered = React.useMemo(() => rows.filter(row => `${row.name} ${row.region}`.toLowerCase().includes(search.toLowerCase()))
    .sort((a, b) => (newsRank(a, profile) ?? baseRank(a, profile)) - (newsRank(b, profile) ?? baseRank(b, profile))), [rows, search, profile]);
  const selected = (search.trim() && filtered.length === 1 ? filtered[0] : rows.find(row => row.id === selectedId)) ?? rows[0];
  const selectedEvents = selected ? data.events.filter(event => event.state_id === selected.id).sort((a, b) => b.published_at.localeCompare(a.published_at)) : [];
  const latestEvents = [...data.events].sort((a, b) => b.published_at.localeCompare(a.published_at)).slice(0, 6);
  const changedCount = rows.filter(row => move(row, profile) !== null && move(row, profile) !== 0).length;
  const affectedCount = rows.filter(row => number(row.news?.news_event_count) > 0).length;
  const hasNews = data.news.length > 0;

  async function startUpdate() {
    setRequesting(true);
    setRequestError(null);
    try {
      const response = await fetch('/api/news/update', { method: 'POST' });
      if (!response.ok) {
        const payload = await response.json() as { error?: string };
        throw new Error(payload.error ?? 'Could not start the news update');
      }
      setData(previous => ({ ...previous, status: { state: 'running', started_at: new Date().toISOString(), finished_at: null, error: null } }));
      await refresh();
    } catch (error) { setRequestError(error instanceof Error ? error.message : 'Could not start the news update'); }
    finally { setRequesting(false); }
  }

  const selectedMove = selected ? move(selected, profile) : null;
  const selectedScore = selected ? newsScore(selected, profile) : null;

  return <main className="nd-page">
    <div className="nd-container">
      <header className="nd-hero">
        <div>
          <p className="nd-eyebrow"><span className="nd-live-dot" /> India data centre siting intelligence</p>
          <h1>State rankings,<br /><em>in context.</em></h1>
          <p className="nd-intro">Compare the original Stage 2 TOPSIS results with a separate news integrated ranking. Explore the developments behind each state’s movement.</p>
          <div className="nd-hero-meta"><span>26 feasible States &amp; UTs</span><span>5% news criterion</span><span>Updated {formatDate(data.as_of)}</span></div>
        </div>
        <div className="nd-update-card">
          <div className="nd-update-head"><span>Latest news cycle</span><span className={`nd-status ${data.status.state}`}>{data.status.state === 'running' ? 'Fetching' : data.status.state === 'failed' ? 'Failed' : hasNews ? 'Ready' : 'No run yet'}</span></div>
          <p>Fetch India data centre developments through Tavily and GNews, then recalculate the separate news ranking.</p>
          <button className="nd-update-button" type="button" onClick={() => void startUpdate()} disabled={!apiAvailable || requesting || data.status.state === 'running'}>
            {data.status.state === 'running' ? 'Updating rankings…' : 'Update from latest news'}
          </button>
          <small>{!apiAvailable ? 'Run npm run dashboard to enable local updates.' : data.status.state === 'running' ? 'The agent is running locally. This may take several minutes.' : 'Original Stage 2 rankings remain unchanged.'}</small>
          {(requestError || data.status.error) && <p className="nd-error" role="alert">{requestError || data.status.error}</p>}
        </div>
      </header>

      <section className="nd-overview" aria-label="Ranking summary">
        <div className="nd-kpi"><span>Original leader</span><strong>{[...rows].sort((a, b) => baseRank(a, profile) - baseRank(b, profile))[0]?.name ?? '—'}</strong><small>Stage 2 · {profileLabels[profile]}</small></div>
        <div className="nd-kpi"><span>News leader</span><strong>{hasNews ? [...rows].sort((a, b) => (newsRank(a, profile) ?? 99) - (newsRank(b, profile) ?? 99))[0]?.name : '—'}</strong><small>{hasNews ? `As of ${formatDate(data.as_of)}` : 'Awaiting first news run'}</small></div>
        <div className="nd-kpi"><span>States with evidence</span><strong>{hasNews ? affectedCount : '—'}<i>{hasNews ? ` / ${rows.length}` : ''}</i></strong><small>{data.events.length} retained developments</small></div>
        <div className="nd-kpi"><span>Rank changes</span><strong>{hasNews ? changedCount : '—'}</strong><small>In the selected profile</small></div>
      </section>

      <section className="nd-section nd-profile-bar" aria-label="Ranking profile">
        <div><p className="nd-section-kicker">Choose a decision lens</p><h2>TOPSIS profile</h2></div>
        <div className="nd-tabs" role="group" aria-label="TOPSIS profile">
          {(Object.keys(profileLabels) as Profile[]).map(option => <button key={option} type="button" className={profile === option ? 'active' : ''} onClick={() => setProfile(option)} aria-pressed={profile === option}>{profileLabels[option]}</button>)}
        </div>
      </section>

      <section className="nd-chart-grid" aria-label="Ranking graphs">
        <div className="nd-panel nd-comparison"><div className="nd-panel-head"><div><p className="nd-section-kicker">Score comparison</p><h2>Original vs. news TOPSIS</h2></div><div className="nd-legend"><span><b className="original" />Original</span><span><b className="integrated" />News integrated</span></div></div><p className="nd-panel-note">Top ten original states · scores from 0 to 1</p><ScoreComparison rows={rows} profile={profile} /></div>
        <div className="nd-panel nd-movement-panel"><div className="nd-panel-head"><div><p className="nd-section-kicker">Position changes</p><h2>Who moved?</h2></div></div><p className="nd-panel-note">Original rank to news integrated rank · lower is better</p>{hasNews ? <RankMovement rows={rows} profile={profile} /> : <p className="nd-empty-small">Run the news agent to see ranking movement.</p>}<div className="nd-method-note"><strong>How to read this</strong><p>News is a 5% sixth criterion. A state can move because of its own developments or other states’ results. The two scores use different criterion sets, so a lower score can accompany a better rank.</p></div></div>
      </section>

      <section className="nd-section nd-ranking-section" aria-label="State ranking comparison">
        <div className="nd-section-head"><div><p className="nd-section-kicker">All feasible states</p><h2>Ranking comparison</h2><p>Select a state to see its scores and the evidence behind its news momentum.</p></div><label className="nd-search"><span className="sr-only">Search state or region</span><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search state or region" type="search" /></label></div>
        <div className="nd-table-wrap"><table className="nd-table"><thead><tr><th>State / region</th><th>Original rank</th><th>Original score</th><th>News rank</th><th>News score</th><th>Movement</th><th>News momentum</th></tr></thead><tbody>{filtered.map(row => <tr key={row.id} className={selected?.id === row.id ? 'selected' : ''} onClick={() => setSelectedId(row.id)} data-state-id={row.id}><td><button type="button" onClick={() => setSelectedId(row.id)} aria-label={`Inspect ${row.name}`}><strong>{row.name}</strong><small>{row.region}</small></button></td><td><span className="nd-rank-number">#{baseRank(row, profile)}</span></td><td>{score(baseScore(row, profile))}</td><td>{newsRank(row, profile) === null ? '—' : <span className="nd-rank-number">#{newsRank(row, profile)}</span>}</td><td>{newsScore(row, profile) === null ? '—' : score(newsScore(row, profile)!)}</td><td><Movement value={move(row, profile)} /></td><td>{row.news ? <div className="nd-momentum-cell"><span>{score(number(row.news.news_momentum))}</span><div className="nd-mini-track"><div style={{ width: `${number(row.news.news_momentum) * 100}%` }} /></div></div> : '—'}</td></tr>)}</tbody></table>{filtered.length === 0 && <p className="nd-empty-small">No states match your search.</p>}</div>
      </section>

      {selected && <section className="nd-detail-grid" aria-label={`${selected.name} ranking details`} data-state-id={selected.id}>
        <div className="nd-panel nd-state-panel"><div className="nd-detail-title"><div><p className="nd-section-kicker">State focus · {selected.region}</p><h2>{selected.name}</h2></div><Movement value={selectedMove} /></div><div className="nd-dual-score"><div><span>Original TOPSIS</span><strong>#{baseRank(selected, profile)}</strong><small>{score(baseScore(selected, profile))} score</small></div><div><span>News integrated</span><strong>{selectedScore === null ? '—' : `#${newsRank(selected, profile)}`}</strong><small>{selectedScore === null ? 'No news run' : `${score(selectedScore)} score`}</small></div></div><p className="nd-explanation">{explainMovement(selected, rows, data.events, profile, hasNews)}</p><a className="nd-district-link" href={`#district-siting/${selected.id}`}>Explore {selected.name} by district and latitude →</a><div className="nd-criteria"><h3>Original siting criteria</h3>{criteria.map(([key, label]) => <div className="nd-criterion" key={key}><span>{label}</span><div><i style={{ width: `${number(selected.baseline[key]) * 100}%` }} /></div><strong>{score(number(selected.baseline[key]))}</strong></div>)}</div></div>
        <div className="nd-panel nd-evidence-panel"><div className="nd-panel-head"><div><p className="nd-section-kicker">News evidence and rank context</p><h2>Evidence for {selected.name}</h2></div><span className="nd-count">{selectedEvents.length} events</span></div>{selectedEvents.length ? <div className="nd-event-list">{selectedEvents.map(event => <EventCard event={event} key={event.event_id} compact />)}</div> : <p className="nd-empty-small">No retained news event for this state. Any movement comes from comparisons with other states.</p>}</div>
      </section>}

      <section className="nd-section nd-latest" aria-label="Latest fetched developments"><div className="nd-section-head"><div><p className="nd-section-kicker">Source-backed updates</p><h2>Latest fetched developments</h2><p>Published dates are shown in UTC. Proposed plans carry less weight than operating facilities.</p></div><span className="nd-asof">Data as of {formatDate(data.as_of)}</span></div>{latestEvents.length ? <div className="nd-latest-grid">{latestEvents.map(event => <EventCard event={event} key={event.event_id} />)}</div> : <p className="nd-empty-small">No fetched developments yet. Start a local update to populate this section.</p>}</section>
      <footer className="nd-footer">Stage 2 original scores remain the reference ranking. News adjusted scores use a separate 5% momentum criterion and do not override Stage 1 feasibility gates.</footer>
    </div>
  </main>;
}
