import * as React from 'react';
import './news-dashboard.css';
import './district-siting.css';

/*
 * District siting page: latitude-aware sub-state results from scripts/run_substate_pipeline.py.
 * Data: data/web/district_siting.json (written by scripts/substate_06_export_web.py).
 * Route: #district-siting or #district-siting/<state_id> (e.g. #district-siting/IN-TN).
 */

type Value = string | number | null;
type District = Record<string, Value>;
type Projection = { lon_min: number; lat_max: number; cos_phi: number; k: number; width: number; height: number; lat_min: number };
type Band = Record<string, Value>;
type Market = { market: string; state_id: string; data_center_count: number; latitude: number; longitude: number };
type Cable = { landing_site: string; latitude: number; longitude: number };
type Payload = {
  projection: Projection;
  band_edges: number[];
  archetypes: string[];
  counts: Record<string, number>;
  latitude_correlations: Record<string, number>;
  bands: Band[];
  markets: Market[];
  cables: Cable[];
  ml_benchmarks: Record<string, Value>[];
  districts: { columns: string[]; rows: Value[][] };
};

const bundled = import.meta.glob<Payload>('../data/web/district_siting.json', { eager: true, import: 'default' });
const payload: Payload | undefined = Object.values(bundled)[0];

type Profile = 'balanced' | 'green_hyperscale' | 'cost_optimized' | 'market_first' | 'ai_thermal_first';
const profileLabels: Record<Profile, string> = {
  balanced: 'Balanced',
  green_hyperscale: 'Green hyperscale',
  cost_optimized: 'Cost optimized',
  market_first: 'Market first',
  ai_thermal_first: 'AI thermal-first'
};

type MetricDef = { id: string; label: string; key: (p: Profile) => string; higherBetter: boolean; scoreOnly: boolean; digits: number; unit?: string };
const metrics: MetricDef[] = [
  { id: 'hybrid', label: 'Hybrid score (TOPSIS + ML)', key: () => 'hybrid_siting_score', higherBetter: true, scoreOnly: true, digits: 1 },
  { id: 'topsis', label: 'TOPSIS · selected profile', key: p => `topsis_${p}`, higherBetter: true, scoreOnly: true, digits: 3 },
  { id: 'score_climate', label: 'Climate score', key: () => 'score_climate', higherBetter: true, scoreOnly: true, digits: 2 },
  { id: 'score_grid', label: 'Grid score', key: () => 'score_grid', higherBetter: true, scoreOnly: true, digits: 2 },
  { id: 'score_renewable', label: 'Renewable score', key: () => 'score_renewable', higherBetter: true, scoreOnly: true, digits: 2 },
  { id: 'score_water', label: 'Water score', key: () => 'score_water', higherBetter: true, scoreOnly: true, digits: 2 },
  { id: 'pue_proxy', label: 'PUE proxy', key: () => 'pue_proxy', higherBetter: false, scoreOnly: false, digits: 2 },
  { id: 'free_cooling_hours', label: 'Free-cooling hours / yr', key: () => 'free_cooling_hours', higherBetter: true, scoreOnly: false, digits: 0, unit: 'h' },
  { id: 'design_wetbulb_c', label: 'Design wet-bulb', key: () => 'design_wetbulb_c', higherBetter: false, scoreOnly: false, digits: 1, unit: '°C' },
  { id: 't2m_hottest_month_c', label: 'Hottest-month mean temp.', key: () => 't2m_hottest_month_c', higherBetter: false, scoreOnly: false, digits: 1, unit: '°C' },
  { id: 'ghi_kwh_m2_day', label: 'Solar GHI', key: () => 'ghi_kwh_m2_day', higherBetter: true, scoreOnly: false, digits: 2, unit: 'kWh/m²/d' }
];

const objectives = [
  ['score_grid', 'Grid proximity'],
  ['score_renewable', 'Renewables'],
  ['score_water', 'Water'],
  ['score_land_affordability', 'Land affordability'],
  ['score_connectivity', 'Connectivity'],
  ['score_climate', 'Climate / cooling']
] as const;

const gates = [
  ['c1_grid_viable', 'C1 Grid'],
  ['c2_renewable_viable', 'C2 Renewables + solar'],
  ['c3_water_viable', 'C3 Groundwater'],
  ['c4_grid_connected', 'C4 Synchronous grid'],
  ['c5_site_climate_viable', 'C5 Elevation / wet-bulb']
] as const;

// Sequential ramp (one hue, dark -> light = worse -> better). Validated as an ordinal ramp
// against the panel surface #14201c with the dataviz validator: monotone L, gaps >= 0.06, light end >= 2:1.
const RAMP = ['#365c38', '#46763a', '#5b8f3d', '#77a942', '#9ec952', '#c8f46f'];
const NO_DATA = '#26302b';

function num(d: District | undefined, key: string): number | null {
  const v = d?.[key];
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}
function str(d: District | undefined, key: string): string { const v = d?.[key]; return v === null || v === undefined ? '' : String(v); }
function fmt(v: number | null, digits: number, unit?: string): string {
  if (v === null) return '—';
  const s = digits === 0 ? Math.round(v).toLocaleString('en-IN') : v.toFixed(digits);
  return unit ? `${s} ${unit}` : s;
}
function bandShort(band: string): string {
  const m = band.match(/^B\d: (\S+) (.+)$/);
  return m ? `${m[1].replace('N', '°N')} · ${m[2]}` : band;
}
function bandRange(band: string): string { return bandShort(band).split(' · ')[0]; }
function bandName(band: string): string { return bandShort(band).split(' · ')[1] ?? band; }

function stateFromHash(): string {
  const [, state] = window.location.hash.replace('#', '').split('/');
  return state ?? '';
}

function quantileBreaks(values: number[], classes: number): number[] {
  const s = [...values].sort((a, b) => a - b);
  return Array.from({ length: classes - 1 }, (_, i) => s[Math.floor(((i + 1) / classes) * (s.length - 1))]);
}
function classOf(v: number, breaks: number[]): number { let i = 0; while (i < breaks.length && v > breaks[i]) i += 1; return i; }

function pathBBox(path: string): [number, number, number, number] | null {
  const nums = path.match(/-?\d+(\.\d+)?/g);
  if (!nums || nums.length < 2) return null;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i + 1 < nums.length; i += 2) {
    const x = Number(nums[i]), y = Number(nums[i + 1]);
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
  }
  return [x0, y0, x1, y1];
}

type Tip = { x: number; y: number; title: string; lines: string[] } | null;

function Tooltip({ tip }: { tip: Tip }) {
  if (!tip) return null;
  return <div className="ds-tooltip" style={{ left: tip.x, top: tip.y }} role="status">
    <strong>{tip.title}</strong>
    {tip.lines.map(line => <span key={line}>{line}</span>)}
  </div>;
}

function useRelativeTip() {
  const ref = React.useRef<HTMLDivElement>(null);
  const [tip, setTip] = React.useState<Tip>(null);
  const show = React.useCallback((event: React.MouseEvent, title: string, lines: string[]) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const x = Math.min(event.clientX - box.left + 14, box.width - 230);
    setTip({ x, y: event.clientY - box.top + 14, title, lines });
  }, []);
  return { ref, tip, show, hide: () => setTip(null) };
}

/* ------------------------------------------------------------------ map */
function DistrictMap({ data, districts, metric, profile, stateFilter, selectedId, onSelect }: {
  data: Payload; districts: District[]; metric: MetricDef; profile: Profile; stateFilter: string; selectedId: string; onSelect: (id: string) => void;
}) {
  const { ref, tip, show, hide } = useRelativeTip();
  const proj = data.projection;
  const project = (lat: number, lon: number): [number, number] => [(lon - proj.lon_min) * proj.cos_phi * proj.k, (proj.lat_max - lat) * proj.k];
  const key = metric.key(profile);

  const population = districts.filter(d => num(d, key) !== null && (!metric.scoreOnly || num(d, 'is_enterprise_feasible') === 1));
  const values = population.map(d => num(d, key)!);
  const breaks = quantileBreaks(values, RAMP.length);
  const colorFor = (d: District) => {
    const v = num(d, key);
    if (v === null || (metric.scoreOnly && num(d, 'is_enterprise_feasible') !== 1)) return NO_DATA;
    const c = classOf(v, breaks);
    return RAMP[metric.higherBetter ? c : RAMP.length - 1 - c];
  };

  const bboxes = React.useMemo(() => new Map(districts.map(d => [str(d, 'district_id'), pathBBox(str(d, 'path'))])), [districts]);
  const viewBox = React.useMemo(() => {
    if (!stateFilter) return `0 0 ${proj.width} ${proj.height}`;
    const boxes = districts.filter(d => str(d, 'state_id') === stateFilter).map(d => bboxes.get(str(d, 'district_id'))).filter(Boolean) as [number, number, number, number][];
    if (!boxes.length) return `0 0 ${proj.width} ${proj.height}`;
    let x0 = Math.min(...boxes.map(b => b[0])), y0 = Math.min(...boxes.map(b => b[1]));
    let x1 = Math.max(...boxes.map(b => b[2])), y1 = Math.max(...boxes.map(b => b[3]));
    const pad = Math.max(x1 - x0, y1 - y0) * 0.12 + 8;
    x0 -= pad; y0 -= pad; x1 += pad; y1 += pad;
    // keep the map's aspect ratio so the panel does not jump
    const aspect = proj.width / proj.height;
    const w = x1 - x0, h = y1 - y0;
    if (w / h > aspect) { const nh = w / aspect; y0 -= (nh - h) / 2; return `${x0} ${y0} ${w} ${nh}`; }
    const nw = h * aspect; x0 -= (nw - w) / 2; return `${x0} ${y0} ${nw} ${h}`;
  }, [stateFilter, districts, bboxes, proj]);
  const scale = Number(viewBox.split(' ')[2]) / proj.width; // shrink strokes/markers when zoomed in

  // legend labels in "better -> " order
  const legendStops = RAMP.map((color, i) => {
    const cls = metric.higherBetter ? i : RAMP.length - 1 - i;
    const lo = cls === 0 ? Math.min(...values) : breaks[cls - 1];
    const hi = cls === RAMP.length - 1 ? Math.max(...values) : breaks[cls];
    return { color, label: `${fmt(lo, metric.digits)}–${fmt(hi, metric.digits)}` };
  });
  const selected = districts.find(d => str(d, 'district_id') === selectedId);

  return <div className="ds-map-wrap" ref={ref} onMouseLeave={hide}>
    <svg className="ds-map" viewBox={viewBox} role="img" aria-label={`Map of Indian districts coloured by ${metric.label}`}>
      <g>
        {districts.map(d => {
          const id = str(d, 'district_id');
          const dim = stateFilter && str(d, 'state_id') !== stateFilter;
          return <path key={id} d={str(d, 'path')} fill={colorFor(d)} opacity={dim ? 0.28 : 1}
            data-district-id={id} data-explain-label={`${str(d, 'district_name')}, ${str(d, 'state_name')}: map coloured by ${metric.label} = ${fmt(num(d, key), metric.digits, metric.unit)}`}
            stroke="#14201c" strokeWidth={0.6 * scale} className="ds-district"
            onClick={() => onSelect(id)}
            onMouseMove={event => show(event, `${str(d, 'district_name')}, ${str(d, 'state_name')}`, [
              `${metric.label}: ${fmt(num(d, key), metric.digits, metric.unit)}`,
              num(d, 'is_enterprise_feasible') === 1
                ? `#${num(d, `rank_${profile}`) ?? '—'} nationally · ${profileLabels[profile]}`
                : str(d, 'feasibility_status'),
              `${(num(d, 'latitude') ?? 0).toFixed(2)}°N · ${bandName(str(d, 'lat_band'))}`
            ])} />;
        })}
      </g>
      {/* latitude band edges */}
      <g className="ds-band-lines" pointerEvents="none">
        {data.band_edges.map(lat => {
          const [, y] = project(lat, proj.lon_min);
          return <g key={lat}>
            <line x1={-2000} x2={4000} y1={y} y2={y} strokeWidth={1 * scale} strokeDasharray={`${6 * scale} ${5 * scale}`} />
            <text x={Number(viewBox.split(' ')[0]) + 8 * scale} y={y - 6 * scale} fontSize={15 * scale}>{lat}°N</text>
          </g>;
        })}
      </g>
      {/* cable landings: diamonds */}
      <g pointerEvents="all">
        {data.cables.map(c => {
          const [x, y] = project(c.latitude, c.longitude);
          const s = 7 * scale;
          return <path key={c.landing_site} className="ds-cable" d={`M${x} ${y - s}L${x + s} ${y}L${x} ${y + s}L${x - s} ${y}Z`} strokeWidth={1.5 * scale}
            onMouseMove={event => show(event, c.landing_site, ['Submarine cable landing'])} />;
        })}
      </g>
      {/* DC markets: circles sized by facility count */}
      <g>
        {data.markets.map(m => {
          const [x, y] = project(m.latitude, m.longitude);
          return <circle key={m.market} className="ds-market" cx={x} cy={y} r={(3 + Math.sqrt(m.data_center_count) * 1.3) * scale} strokeWidth={1.5 * scale}
            onMouseMove={event => show(event, m.market, [`${m.data_center_count} existing data centres`])} />;
        })}
      </g>
      {selected && <path d={str(selected, 'path')} fill="none" stroke="#ffffff" strokeWidth={2.2 * scale} pointerEvents="none" />}
    </svg>
    <Tooltip tip={tip} />
    <div className="ds-legend" aria-label="Map legend">
      <div className="ds-legend-ramp">
        <span className="ds-legend-title">{metric.label} · {metric.higherBetter ? 'higher is better' : 'lower is better'} · brighter = better</span>
        <div className="ds-legend-swatches">
          {legendStops.map(stop => <div key={stop.color}><i style={{ background: stop.color }} /><small>{stop.label}</small></div>)}
        </div>
      </div>
      <div className="ds-legend-keys">
        <span><i className="ds-key-nodata" />{metric.scoreOnly ? 'Infeasible (Stage 1)' : 'No data'}</span>
        <span><i className="ds-key-market" />DC market (size = facilities)</span>
        <span><i className="ds-key-cable" />Cable landing</span>
        <span><i className="ds-key-band" />Latitude band edge</span>
      </div>
    </div>
  </div>;
}

/* --------------------------------------------------------- latitude profile */
function LatitudeProfile({ data, districts, metric, profile, selectedId, onSelect }: {
  data: Payload; districts: District[]; metric: MetricDef; profile: Profile; selectedId: string; onSelect: (id: string) => void;
}) {
  const { ref, tip, show, hide } = useRelativeTip();
  const key = metric.key(profile);
  const pts = districts.filter(d => num(d, key) !== null && num(d, 'c4_grid_connected') === 1 && (!metric.scoreOnly || num(d, 'is_enterprise_feasible') === 1));
  const W = 760, H = 430, m = { l: 46, r: 170, t: 14, b: 40 }; // right gutter holds band names
  const xs = pts.map(d => num(d, key)!);
  const xmin = Math.min(...xs), xmax = Math.max(...xs);
  const pad = (xmax - xmin) * 0.04 || 1;
  const x = (v: number) => m.l + ((v - (xmin - pad)) / (xmax - xmin + 2 * pad)) * (W - m.l - m.r);
  const latLo = 6.5, latHi = 36;
  const y = (lat: number) => m.t + ((latHi - lat) / (latHi - latLo)) * (H - m.t - m.b);
  const xticks = Array.from({ length: 5 }, (_, i) => xmin + ((xmax - xmin) * i) / 4);
  const rho = data.latitude_correlations[key];
  const selected = pts.find(d => str(d, 'district_id') === selectedId);

  return <div className="ds-profile-wrap" ref={ref} onMouseLeave={hide}>
    <p className="nd-panel-note">
      Each dot is a district{metric.scoreOnly ? ' that passed Stage 1' : ' on the mainland grid'}. North is up.
      {rho !== undefined && <> Spearman ρ with latitude: <strong className="ds-rho">{rho > 0 ? '+' : ''}{rho.toFixed(2)}</strong>.</>}
    </p>
    <svg viewBox={`0 0 ${W} ${H}`} className="ds-profile" role="img" aria-label={`${metric.label} against latitude for ${pts.length} districts`}>
      {[10, 15, 20, 25, 30, 35].map(lat => <g key={lat} className="ds-axis">
        <line x1={m.l} x2={W - m.r} y1={y(lat)} y2={y(lat)} className={data.band_edges.includes(lat) ? 'edge' : 'grid'} />
        <text x={m.l - 8} y={y(lat) + 4} textAnchor="end">{lat}°N</text>
      </g>)}
      {data.bands.map(b => {
        const lo = Math.max(num(b, 'lat_min') ?? latLo, latLo), hi = Math.min(num(b, 'lat_max') ?? latHi, latHi);
        return <text key={str(b, 'lat_band')} className="ds-band-label" x={W - m.r + 14} y={y((lo + hi) / 2) + 4} textAnchor="start">{bandName(str(b, 'lat_band'))}</text>;
      })}
      {xticks.map(v => <g key={v} className="ds-axis">
        <line x1={x(v)} x2={x(v)} y1={H - m.b} y2={H - m.b + 5} className="tick" />
        <text x={x(v)} y={H - m.b + 19} textAnchor="middle">{fmt(v, metric.digits)}</text>
      </g>)}
      <text className="ds-axis-title" x={(m.l + W - m.r) / 2} y={H - 4} textAnchor="middle">{metric.label}{metric.unit ? ` (${metric.unit})` : ''} →</text>
      {pts.map(d => {
        const id = str(d, 'district_id');
        const cx = x(num(d, key)!), cy = y(num(d, 'latitude')!);
        return <g key={id} onClick={() => onSelect(id)} className="ds-dot-hit" data-district-id={id}
          data-explain-label={`${str(d, 'district_name')}, ${str(d, 'state_name')}: ${metric.label} ${fmt(num(d, key), metric.digits, metric.unit)} at ${num(d, 'latitude')!.toFixed(2)}°N`}
          onMouseMove={event => show(event, `${str(d, 'district_name')}, ${str(d, 'state_id').slice(3)}`, [
            `${metric.label}: ${fmt(num(d, key), metric.digits, metric.unit)}`, `${num(d, 'latitude')!.toFixed(2)}°N`])}>
          <circle cx={cx} cy={cy} r={9} fill="transparent" />
          <circle cx={cx} cy={cy} r={4} className="ds-dot" />
        </g>;
      })}
      {selected && <circle cx={x(num(selected, key)!)} cy={y(num(selected, 'latitude')!)} r={7} className="ds-dot-selected" pointerEvents="none" />}
    </svg>
    <Tooltip tip={tip} />
  </div>;
}

/* ------------------------------------------------------------ detail panel */
function Fact({ label, value }: { label: string; value: string }) {
  return <div className="ds-fact"><span>{label}</span><strong>{value}</strong></div>;
}

function DistrictDetail({ d, profile }: { d: District | undefined; profile: Profile }) {
  if (!d) return <div className="nd-panel"><p className="nd-empty-small">Select a district on the map, chart or table.</p></div>;
  const feasible = num(d, 'is_enterprise_feasible') === 1;
  const hyperscale = num(d, 'is_hyperscale_feasible') === 1;
  return <div className="nd-panel ds-detail" data-district-id={str(d, 'district_id')}>
    <div className="nd-detail-title">
      <div>
        <p className="nd-section-kicker">{str(d, 'state_name')} · {bandShort(str(d, 'lat_band'))}</p>
        <h2>{str(d, 'district_name')}</h2>
        <p className="ds-coords">{num(d, 'latitude')!.toFixed(3)}°N, {num(d, 'longitude')!.toFixed(3)}°E</p>
      </div>
      <span className={`ds-status ${hyperscale ? 'hyper' : feasible ? 'ok' : 'fail'}`}>
        {hyperscale ? '✓ Hyperscale' : feasible ? '✓ Enterprise' : '✕ Infeasible'}
      </span>
    </div>

    <div className="nd-dual-score">
      <div><span>Hybrid score</span><strong>{fmt(num(d, 'hybrid_siting_score'), 1)}</strong><small>{str(d, 'tier') || '—'}{num(d, 'is_whitespace') === 1 ? ' · whitespace' : ''}</small></div>
      <div><span>{profileLabels[profile]} TOPSIS</span><strong>{num(d, `rank_${profile}`) === null ? '—' : `#${num(d, `rank_${profile}`)}`}</strong><small>{num(d, `band_rank_${profile}`) === null ? 'Not ranked' : `#${num(d, `band_rank_${profile}`)} in its latitude band · ${fmt(num(d, `topsis_${profile}`), 3)}`}</small></div>
    </div>

    <div className="ds-gates" aria-label="Stage 1 feasibility gates">
      {gates.map(([key, label]) => {
        const pass = num(d, key) === 1;
        const basis = key === 'c1_grid_viable' && pass && str(d, 'c1_basis') === 'state_inherited' ? ' (state)' : '';
        return <span key={key} className={pass ? 'pass' : 'fail'}><b aria-hidden="true">{pass ? '✓' : '✕'}</b>{label}{basis}<span className="sr-only">{pass ? ' passed' : ' failed'}</span></span>;
      })}
    </div>

    {feasible && <div className="nd-criteria">
      <h3>Stage 2 objectives (0–1, among feasible districts)</h3>
      {objectives.map(([key, label]) => <div className="nd-criterion" key={key}><span>{label}</span><div><i style={{ width: `${(num(d, key) ?? 0) * 100}%` }} /></div><strong>{fmt(num(d, key), 2)}</strong></div>)}
    </div>}

    <div className="ds-facts">
      <h3>Climate at this latitude</h3>
      <Fact label="PUE proxy" value={fmt(num(d, 'pue_proxy'), 2)} />
      <Fact label="Free cooling" value={fmt(num(d, 'free_cooling_hours'), 0, 'h/yr')} />
      <Fact label="Design wet-bulb" value={fmt(num(d, 'design_wetbulb_c'), 1, '°C')} />
      <Fact label="Hottest month" value={fmt(num(d, 't2m_hottest_month_c'), 1, '°C')} />
      <Fact label="Solar GHI" value={fmt(num(d, 'ghi_kwh_m2_day'), 2, 'kWh/m²/d')} />
      <Fact label="Optimal PV tilt" value={fmt(num(d, 'pv_optimal_tilt_deg'), 1, '°')} />
      <Fact label="Elevation" value={fmt(num(d, 'elevation_m'), 0, 'm')} />
      <h3>Infrastructure &amp; water</h3>
      <Fact label="Located EHV ≤100 km" value={fmt(num(d, 'ehv_mva_within_100km'), 0, 'MVA')} />
      <Fact label="Nearest 400 kV+" value={fmt(num(d, 'dist_nearest_400kv_km'), 0, 'km')} />
      <Fact label="Nearest DC market" value={fmt(num(d, 'dist_nearest_dc_market_km'), 0, 'km')} />
      <Fact label="Nearest cable landing" value={fmt(num(d, 'dist_nearest_cable_landing_km'), 0, 'km')} />
      <Fact label={`Groundwater depth${num(d, 'gw_imputed') === 1 ? ' (est.)' : ''}`} value={fmt(num(d, 'gw_latest_depth_mbgl'), 1, 'mbgl')} />
      <Fact label="GW trend 2015–25" value={`${fmt(num(d, 'gw_trend_2015_25_mbgl_per_yr'), 2)} m/yr`} />
      <Fact label="Existing DCs here" value={fmt(num(d, 'dc_count_in_district'), 0)} />
      <Fact label="ML build propensity" value={num(d, 'ml_propensity_oof') === null ? '—' : `${Math.round(num(d, 'ml_propensity_oof')! * 100)}th pct`} />
    </div>
    {!feasible && <p className="nd-explanation">{str(d, 'feasibility_status')}</p>}
  </div>;
}

/* -------------------------------------------------------------- band cards */
function BandCards({ data, onSelectByName }: { data: Payload; onSelectByName: (name: string, state: string) => void }) {
  const stats = [
    ['mean_pue_proxy', 'Mean PUE proxy', 2, false],
    ['mean_free_cooling_hours', 'Free-cooling h/yr', 0, true],
    ['mean_design_wetbulb_c', 'Design wet-bulb °C', 1, false],
    ['mean_ghi_kwh_m2_day', 'Solar GHI kWh/m²/d', 2, true]
  ] as const;
  const max = (k: string) => Math.max(...data.bands.map(b => num(b, k) ?? 0));
  return <div className="ds-bands">
    {[...data.bands].reverse().map(b => {
      const band = str(b, 'lat_band');
      const tops = str(b, 'top3_balanced').split('; ').filter(Boolean);
      return <article className="ds-band" key={band} data-lat-band={band}>
        <p className="nd-section-kicker">{bandRange(band)}</p>
        <h3>{bandName(band)}</h3>
        <p className="ds-band-counts"><strong>{num(b, 'enterprise_feasible')}</strong> / {num(b, 'districts')} feasible · <strong>{num(b, 'hyperscale_feasible')}</strong> hyperscale</p>
        {stats.map(([k, label, digits]) => <div className="ds-band-stat" key={k}>
          <span>{label}</span><strong>{fmt(num(b, k), digits)}</strong>
          <div><i style={{ width: `${((num(b, k) ?? 0) / (max(k) || 1)) * 100}%` }} /></div>
        </div>)}
        <p className="ds-band-top">Top balanced</p>
        <ol>{tops.map(t => {
          const m = t.match(/^(.*) \((\w+)\)$/);
          const name = m ? m[1] : t, st = m ? `IN-${m[2]}` : '';
          return <li key={t}><button type="button" onClick={() => onSelectByName(name, st)}>{t}</button></li>;
        })}</ol>
      </article>;
    })}
  </div>;
}

/* ----------------------------------------------------------------- page */
export default function DistrictSitingDashboard() {
  if (!payload) {
    return <main className="nd-page"><div className="nd-container"><header className="nd-hero ds-hero-empty"><div>
      <p className="nd-eyebrow"><span className="nd-live-dot" /> District siting</p>
      <h1>No district data <em>yet.</em></h1>
      <p className="nd-intro">Run <code>.venv/bin/python scripts/run_substate_pipeline.py</code> to build <code>data/web/district_siting.json</code>, then reload.</p>
    </div></header></div></main>;
  }
  return <DistrictSitingContent data={payload} />;
}

function DistrictSitingContent({ data }: { data: Payload }) {
  const districts = React.useMemo<District[]>(() => data.districts.rows.map(row => Object.fromEntries(data.districts.columns.map((c, i) => [c, row[i]]))), [data]);
  const states = React.useMemo(() => [...new Map(districts.map(d => [str(d, 'state_id'), str(d, 'state_name')])).entries()].sort((a, b) => a[1].localeCompare(b[1])), [districts]);

  const [profile, setProfile] = React.useState<Profile>('balanced');
  const [metricId, setMetricId] = React.useState('hybrid');
  const [profileMetricId, setProfileMetricId] = React.useState('free_cooling_hours');
  const [stateFilter, setStateFilter] = React.useState(stateFromHash);
  const [bandFilter, setBandFilter] = React.useState('');
  const [search, setSearch] = React.useState('');
  const [feasibleOnly, setFeasibleOnly] = React.useState(true);
  const [limit, setLimit] = React.useState(25);
  const metric = metrics.find(m => m.id === metricId) ?? metrics[0];
  const profileMetric = metrics.find(m => m.id === profileMetricId) ?? metrics[7];

  const byRank = React.useCallback((a: District, b: District) => (num(a, `rank_${profile}`) ?? 1e9) - (num(b, `rank_${profile}`) ?? 1e9), [profile]);
  const defaultId = React.useCallback((st: string) => {
    const pool = districts.filter(d => !st || str(d, 'state_id') === st);
    return str([...pool].sort(byRank)[0], 'district_id');
  }, [districts, byRank]);
  const [selectedId, setSelectedId] = React.useState(() => defaultId(stateFromHash()));

  React.useEffect(() => {
    const onHash = () => { const st = stateFromHash(); setStateFilter(st); if (st) setSelectedId(defaultId(st)); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, [defaultId]);

  function changeState(st: string) {
    setStateFilter(st);
    window.history.replaceState(null, '', `#district-siting${st ? `/${st}` : ''}`);
    if (st && str(districts.find(d => str(d, 'district_id') === selectedId), 'state_id') !== st) setSelectedId(defaultId(st));
  }
  function selectByName(name: string, st: string) {
    const d = districts.find(x => str(x, 'district_name') === name && (!st || str(x, 'state_id') === st));
    if (d) setSelectedId(str(d, 'district_id'));
  }

  const tableRows = React.useMemo(() => districts
    .filter(d => !stateFilter || str(d, 'state_id') === stateFilter)
    .filter(d => !bandFilter || str(d, 'lat_band') === bandFilter)
    .filter(d => !feasibleOnly || num(d, 'is_enterprise_feasible') === 1)
    .filter(d => `${str(d, 'district_name')} ${str(d, 'state_name')}`.toLowerCase().includes(search.toLowerCase()))
    .sort(byRank), [districts, stateFilter, bandFilter, feasibleOnly, search, byRank]);

  const selected = districts.find(d => str(d, 'district_id') === selectedId);
  const scope = stateFilter ? districts.filter(d => str(d, 'state_id') === stateFilter) : districts;
  const stateName = states.find(s => s[0] === stateFilter)?.[1];
  const leader = [...scope].sort(byRank)[0];
  const corr = data.latitude_correlations;
  const ens = data.ml_benchmarks.find(b => str(b, 'model').startsWith('Ensemble'));

  return <main className="nd-page ds-page">
    <div className="nd-container">
      <header className="nd-hero">
        <div>
          <p className="nd-eyebrow"><span className="nd-live-dot" /> Latitude-aware sub-state siting</p>
          <h1>{data.counts.districts} districts,<br /><em>by latitude.</em></h1>
          <p className="nd-intro">The state rankings, resolved to district level. Each district is scored at its own coordinates, using measured climate, cooling physics, solar geometry, grid proximity and groundwater, then ranked with the same Pareto and TOPSIS method plus a sixth climate objective.</p>
          <div className="nd-hero-meta">
            <span>7.2°N – 35.0°N</span><span>4 latitude bands</span><span>NASA POWER climate normals</span><span>5 operator profiles</span>
            <a className="ds-hero-link" href="#india-rankings">← State rankings</a>
          </div>
        </div>
        <div className="nd-update-card ds-finding">
          <div className="nd-update-head"><span>What latitude explains</span><span className="nd-status">Measured</span></div>
          <ul className="ds-corr">
            {([['free_cooling_hours', 'Free-cooling hours'], ['pue_proxy', 'PUE proxy'], ['ghi_kwh_m2_day', 'Solar GHI'], ['t2m_hottest_month_c', 'Hottest-month temp.']] as const)
              .filter(([k]) => corr[k] !== undefined).map(([k, label]) => <li key={k}>
                <span>{label}</span>
                <div className="ds-corr-track"><i className={corr[k] < 0 ? 'neg' : 'pos'} style={{ width: `${Math.abs(corr[k]) * 50}%`, [corr[k] < 0 ? 'right' : 'left']: '50%' } as React.CSSProperties} /></div>
                <strong>{corr[k] > 0 ? '+' : ''}{corr[k].toFixed(2)}</strong>
              </li>)}
          </ul>
          <small>Spearman ρ with latitude across all districts. Going north brings cooler, drier winters, so cooling energy falls, but peak summer heat does not, and solar yield drops.</small>
        </div>
      </header>

      <section className="nd-overview" aria-label="District summary">
        <div className="nd-kpi"><span>Stage 1 feasible</span><strong>{data.counts.enterprise_feasible}<i> / {data.counts.districts}</i></strong><small>{data.counts.hyperscale_feasible} hyperscale-ready</small></div>
        <div className="nd-kpi"><span>Pareto frontier</span><strong>{data.counts.pareto_optimal}</strong><small>Non-dominated on 6 objectives</small></div>
        <div className="nd-kpi"><span>{stateName ? `Leader · ${stateName}` : 'National leader'}</span><strong>{str(leader, 'district_name') || '—'}</strong><small>{profileLabels[profile]} profile</small></div>
        <div className="nd-kpi"><span>Whitespace</span><strong>{data.counts.whitespace}</strong><small>Tier-1 districts with no DC yet</small></div>
      </section>

      <section className="nd-section ds-controls" aria-label="Filters">
        <div className="nd-tabs" role="group" aria-label="TOPSIS profile">
          {(Object.keys(profileLabels) as Profile[]).map(p => <button key={p} type="button" className={profile === p ? 'active' : ''} aria-pressed={profile === p} onClick={() => setProfile(p)}>{profileLabels[p]}</button>)}
        </div>
        <label className="ds-select"><span>Colour map by</span>
          <select value={metricId} onChange={e => setMetricId(e.target.value)}>{metrics.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}</select>
        </label>
        <label className="ds-select"><span>State</span>
          <select value={stateFilter} onChange={e => changeState(e.target.value)}>
            <option value="">All India</option>
            {states.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
      </section>

      <section className="ds-main-grid">
        <div className="nd-panel ds-map-panel">
          <div className="nd-panel-head"><div><p className="nd-section-kicker">{stateName ?? 'All India'} · click a district</p><h2>Siting map</h2></div>
            {stateFilter && <button type="button" className="ds-chip" onClick={() => changeState('')}>Show all India</button>}</div>
          <DistrictMap data={data} districts={districts} metric={metric} profile={profile} stateFilter={stateFilter} selectedId={selectedId} onSelect={setSelectedId} />
        </div>
        <DistrictDetail d={selected} profile={profile} />
      </section>

      <section className="nd-section" aria-label="Latitude bands">
        <div className="nd-section-head"><div><p className="nd-section-kicker">Zonal comparison</p><h2>Latitude bands</h2><p>Means across all districts in each band. Bars compare bands; top three use the balanced profile.</p></div></div>
        <BandCards data={data} onSelectByName={selectByName} />
      </section>

      <section className="nd-section nd-panel" aria-label="Latitude profile">
        <div className="nd-panel-head"><div><p className="nd-section-kicker">Latitude profile</p><h2>{profileMetric.label} vs. latitude</h2></div>
          <label className="ds-select"><span>Metric</span>
            <select value={profileMetricId} onChange={e => setProfileMetricId(e.target.value)}>{metrics.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}</select>
          </label></div>
        <LatitudeProfile data={data} districts={districts} metric={profileMetric} profile={profile} selectedId={selectedId} onSelect={setSelectedId} />
      </section>

      <section className="nd-section" aria-label="District ranking table">
        <div className="nd-section-head">
          <div><p className="nd-section-kicker">{profileLabels[profile]} profile{stateName ? ` · ${stateName}` : ''}</p><h2>District ranking</h2><p>{tableRows.length} districts match. Ranks are national; the band rank compares districts within the same latitude band.</p></div>
          <div className="ds-table-filters">
            <label className="ds-select"><span>Band</span>
              <select value={bandFilter} onChange={e => setBandFilter(e.target.value)}><option value="">All bands</option>{data.bands.map(b => <option key={str(b, 'lat_band')} value={str(b, 'lat_band')}>{bandShort(str(b, 'lat_band'))}</option>)}</select>
            </label>
            <label className="ds-check"><input type="checkbox" checked={feasibleOnly} onChange={e => setFeasibleOnly(e.target.checked)} /> Feasible only</label>
            <label className="nd-search"><span className="sr-only">Search district or state</span><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search district or state" type="search" /></label>
          </div>
        </div>
        <div className="nd-table-wrap"><table className="nd-table">
          <thead><tr><th>District / state</th><th>Rank</th><th>Band rank</th><th>Latitude</th><th>TOPSIS</th><th>Hybrid</th><th>PUE proxy</th><th>Free cooling</th><th>Status</th></tr></thead>
          <tbody>{tableRows.slice(0, limit).map(d => {
            const id = str(d, 'district_id');
            return <tr key={id} className={id === selectedId ? 'selected' : ''} onClick={() => setSelectedId(id)} data-district-id={id}>
              <td><button type="button" onClick={() => setSelectedId(id)} aria-label={`Inspect ${str(d, 'district_name')}`}><strong>{str(d, 'district_name')}{num(d, 'is_whitespace') === 1 && <span className="ds-ws">whitespace</span>}</strong><small>{str(d, 'state_name')} · {bandName(str(d, 'lat_band'))}</small></button></td>
              <td>{num(d, `rank_${profile}`) === null ? '—' : <span className="nd-rank-number">#{num(d, `rank_${profile}`)}</span>}</td>
              <td>{num(d, `band_rank_${profile}`) === null ? '—' : `#${num(d, `band_rank_${profile}`)}`}</td>
              <td>{num(d, 'latitude')!.toFixed(2)}°N</td>
              <td>{fmt(num(d, `topsis_${profile}`), 3)}</td>
              <td>{fmt(num(d, 'hybrid_siting_score'), 1)}</td>
              <td>{fmt(num(d, 'pue_proxy'), 2)}</td>
              <td>{fmt(num(d, 'free_cooling_hours'), 0)}</td>
              <td className="ds-status-cell">{num(d, 'is_hyperscale_feasible') === 1 ? 'Hyperscale' : num(d, 'is_enterprise_feasible') === 1 ? 'Enterprise' : str(d, 'feasibility_status').replace('FAIL: ', '✕ ')}</td>
            </tr>;
          })}</tbody>
        </table>
          {tableRows.length === 0 && <p className="nd-empty-small ds-pad">No districts match these filters.</p>}
          {tableRows.length > limit && <button type="button" className="ds-more" onClick={() => setLimit(l => l + 50)}>Show 50 more ({tableRows.length - limit} remaining)</button>}
        </div>
      </section>

      <footer className="nd-footer">
        <strong>Method notes.</strong> Climate: NASA POWER 2001–2020 monthly normals at each district centroid; free-cooling hours and the PUE proxy come from a synthetic 8,760-hour profile with dew-point and wet-bulb limits, and the coefficients are uncalibrated assumptions. Grid proximity uses only substations that could be located, about 32% of EHV capacity at district-centroid precision; where located capacity is short, C1 falls back to the state result, marked “(state)”. Land cost, RE headroom and waterbody density are inherited from the state. The ML propensity is a leave-states-out out-of-fold estimate of where operators have built{ens ? ` (ensemble ROC-AUC ${fmt(num(ens, 'roc_auc'), 2)}, PR-AUC ${fmt(num(ens, 'pr_auc'), 2)} vs. ${fmt(num(ens, 'pr_auc_baseline'), 3)} base rate)` : ''}. Hybrid = 60% TOPSIS percentile + 40% propensity percentile.
      </footer>
    </div>
  </main>;
}
