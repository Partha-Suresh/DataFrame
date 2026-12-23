import * as React from 'react';
import './ask-why.css';

/*
 * Ctrl+click (⌘+click on Mac) anything on any page to ask Claude "why?" / "why not?" about it.
 * Holding the key outlines the element under the pointer. The question goes to the local API
 * (POST /api/explain in scripts/dashboard_server.py), which adds the project's own data rows for
 * any ids found on the element or its ancestors:
 *   data-district-id, data-state-id, data-event-id, data-lat-band, data-explain-label
 */

type Ids = { districtId?: string; stateId?: string; eventId?: string; latBand?: string };
type Target = { label: string; context: string; ids: Ids; page: string; profile: string; x: number; y: number };
type Turn = { question: string; answer?: string; error?: string };

const SCOPES = 'tr, article, .nd-panel, .nd-kpi, .ds-band, .nd-update-card, [data-explain-scope], section, main';
const clip = (s: string, n: number) => { const t = s.replace(/\s+/g, ' ').trim(); return t.length > n ? `${t.slice(0, n)}…` : t; };

function describe(el: Element, x: number, y: number): Target {
  const ids: Ids = {};
  for (let node: Element | null = el; node; node = node.parentElement) {
    const d = (node as HTMLElement).dataset ?? {};
    ids.districtId ??= d.districtId; ids.stateId ??= d.stateId; ids.eventId ??= d.eventId; ids.latBand ??= d.latBand;
  }
  const labelled = el.closest('[data-explain-label]') as HTMLElement | null;
  const ownText = (el as HTMLElement).innerText ?? el.textContent ?? '';
  const label = labelled?.dataset.explainLabel
    || clip(ownText, 200)
    || el.getAttribute('aria-label') || el.closest('[aria-label]')?.getAttribute('aria-label')
    || el.tagName.toLowerCase();
  const scope = (el.closest(SCOPES) as HTMLElement | null) ?? document.body;
  // The selected profile tab (Balanced, Market first, ...) decides which ranking "why not #1?" refers to.
  const profile = document.querySelector('.nd-tabs button.active, .nd-tabs [aria-pressed="true"]')?.textContent?.trim() ?? '';
  return { label, context: clip(scope.innerText ?? '', 1500), ids, page: window.location.hash || '#home', profile, x, y };
}

function Answer({ text }: { text: string }) {
  // Plain text with optional "- " bullets and **bold**.
  const inline = (s: string) => s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith('**') && part.endsWith('**') ? <strong key={i}>{part.slice(2, -2)}</strong> : part);
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];
  const flush = () => { if (bullets.length) { blocks.push(<ul key={blocks.length}>{bullets.map((b, i) => <li key={i}>{inline(b)}</li>)}</ul>); bullets = []; } };
  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (/^[-•*]\s+/.test(line)) { bullets.push(line.replace(/^[-•*]\s+/, '')); continue; }
    flush();
    if (line) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ''))}</p>);
  }
  flush();
  return <div className="aw-answer">{blocks}</div>;
}

export default function AskWhy() {
  const [armed, setArmed] = React.useState(false);
  const [rect, setRect] = React.useState<DOMRect | null>(null);
  const [target, setTarget] = React.useState<Target | null>(null);
  const [turns, setTurns] = React.useState<Turn[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [draft, setDraft] = React.useState('');
  const panelRef = React.useRef<HTMLDivElement>(null);
  const abortRef = React.useRef<AbortController | null>(null);

  const close = React.useCallback(() => { abortRef.current?.abort(); setTarget(null); setTurns([]); setBusy(false); setDraft(''); }, []);

  React.useEffect(() => {
    const isMod = (e: KeyboardEvent | MouseEvent) => e.ctrlKey || e.metaKey;
    const inPanel = (n: EventTarget | null) => n instanceof Node && !!panelRef.current?.contains(n);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
      setArmed(isMod(e));
      if (!isMod(e)) setRect(null);
    };
    const onMove = (e: MouseEvent) => {
      if (!isMod(e) || inPanel(e.target) || !(e.target instanceof Element)) { setRect(null); return; }
      setArmed(true);
      setRect(e.target.getBoundingClientRect());
    };
    const onClick = (e: MouseEvent) => {
      if (!isMod(e) || inPanel(e.target) || !(e.target instanceof Element)) return;
      e.preventDefault();          // stop Ctrl+click opening links in a new tab
      e.stopPropagation();         // and stop the page reacting to the click
      abortRef.current?.abort();
      setTurns([]); setBusy(false); setDraft('');
      setTarget(describe(e.target, e.clientX, e.clientY));
      setRect(null);
    };
    const onBlur = () => { setArmed(false); setRect(null); };
    window.addEventListener('keydown', onKey);
    window.addEventListener('keyup', onKey);
    window.addEventListener('mousemove', onMove, true);
    window.addEventListener('click', onClick, true);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('keyup', onKey);
      window.removeEventListener('mousemove', onMove, true);
      window.removeEventListener('click', onClick, true);
      window.removeEventListener('blur', onBlur);
    };
  }, [close]);

  async function ask(question: string) {
    if (!target || busy || !question.trim()) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setDraft('');
    setTurns(prev => [...prev, { question }]);
    let result: Turn = { question };
    try {
      const previous = turns.filter(t => t.answer).map(t => `Q: ${t.question}\nA: ${t.answer}`).join('\n');
      const response = await fetch('/api/explain', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: previous ? `${previous}\nFollow-up: ${question}` : question, label: target.label, context: target.context, ids: target.ids, page: target.page, profile: target.profile }),
        signal: controller.signal
      });
      const payload = await response.json().catch(() => ({})) as { answer?: string; error?: string };
      if (!response.ok && !payload.error) throw new Error('offline'); // proxy error: API not running
      result = response.ok && payload.answer ? { question, answer: payload.answer } : { question, error: payload.error ?? 'No answer came back.' };
    } catch (error) {
      if (controller.signal.aborted) return;
      result = { question, error: error instanceof Error && error.message !== 'offline' && !(error instanceof TypeError)
        ? error.message
        : 'The local server is not running. Start it with: .venv/bin/python scripts/dashboard_server.py' };
    }
    setTurns(prev => [...prev.slice(0, -1), result]);
    setBusy(false);
  }

  // Keep the panel on screen: open beside the click, upward when the click is in the lower half,
  // and never taller than the space on that side (the thread scrolls inside it).
  let style: React.CSSProperties | undefined;
  if (target) {
    const left = Math.max(12, Math.min(target.x + 14, window.innerWidth - 432));
    const below = window.innerHeight - target.y - 26;
    const above = target.y - 26;
    style = below >= above
      ? { left, top: target.y + 14, maxHeight: Math.min(560, Math.max(below, 260)) }
      : { left, bottom: window.innerHeight - target.y + 14, maxHeight: Math.min(560, Math.max(above, 260)) };
  }

  return <>
    {armed && rect && <div className="aw-outline" style={{ left: rect.left - 3, top: rect.top - 3, width: rect.width + 6, height: rect.height + 6 }} aria-hidden="true" />}
    {!target && <div className={`aw-hint ${armed ? 'armed' : ''}`} aria-hidden="true"><kbd>Ctrl</kbd> + click anything to ask why</div>}
    {target && <div className="aw-panel" style={style} ref={panelRef} role="dialog" aria-label="Ask why about the selected element">
      <div className="aw-head">
        <span>Ask about</span>
        <button type="button" className="aw-close" onClick={close} aria-label="Close">×</button>
      </div>
      <p className="aw-target">{clip(target.label, 140)}</p>
      <div className="aw-thread">
        {turns.map((t, i) => <div key={i} className="aw-turn">
          <p className="aw-q">{t.question}</p>
          {t.answer && <Answer text={t.answer} />}
          {t.error && <p className="aw-error" role="alert">{t.error}</p>}
          {!t.answer && !t.error && <p className="aw-loading">Thinking…</p>}
        </div>)}
      </div>
      <div className="aw-quick">
        <button type="button" disabled={busy} onClick={() => void ask('Why?')}>Why?</button>
        <button type="button" disabled={busy} onClick={() => void ask('Why not?')}>Why not?</button>
      </div>
      <form className="aw-form" onSubmit={e => { e.preventDefault(); void ask(draft); }}>
        <input value={draft} onChange={e => setDraft(e.target.value)} placeholder={turns.length ? 'Ask a follow-up…' : 'Or ask anything about this…'} disabled={busy} autoFocus aria-label="Your question" />
        <button type="submit" disabled={busy || !draft.trim()}>Ask</button>
      </form>
      <small className="aw-foot">Answered by Claude from this project's data · Esc to close</small>
    </div>}
  </>;
}
