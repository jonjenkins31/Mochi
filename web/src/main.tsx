// The shared screen: header, an optional stage the app fills, the chat, and a side panel (Agentic plus the app's tabs).
import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './aether-tokens.css';
import './app.css';
import { health, interrupt, listen, loadConfig, say, type Config, type Health } from './agent.ts';
import { empty, onEvent, sent, type AgentEvent } from './chat.ts';
import { Chat } from './Chat.tsx';
import { voice } from './voice.ts';

const speaker = voice();

type Seen = { at: string; kind: string; text: string };
const STAGE = 'jaegerUi';   // messages with the stage page: {jaegerUi: 'who', who, mic} from it, {jaegerUi: 'mic'} to it

function App() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [chat, setChat] = useState(empty);
  const [h, setH] = useState<Health | null>(null);
  const [seen, setSeen] = useState<Seen[]>([]);
  const [tab, setTab] = useState('Agentic');
  const [mic, setMic] = useState<boolean | null>(null);
  const who = useRef<object>({}), stage = useRef<HTMLIFrameElement>(null);
  const plays = useRef(false);   // config.voice: this screen plays her voice (an app whose stage plays it sets it false)

  useEffect(() => { loadConfig().then(c => { setCfg(c); plays.current = c.voice !== false; document.title = c.title; }); }, []);
  useEffect(() => {
    const tick = () => health().then(setH); tick();
    const t = setInterval(tick, 3000); return () => clearInterval(t);
  }, []);
  useEffect(() => listen((e: AgentEvent & { pcm?: string; rate?: number }) => {
    setChat(c => onEvent(c, e));
    if (plays.current && e.event === 'audio' && e.pcm && e.rate) speaker.play(e.pcm, e.rate);
    // 'mic' is the agent's live microphone level, about 30 a second: a meter, not something that happened
    if (e.event && !['audio', 'assistant', 'user', 'mic'].includes(e.event))
      setSeen(s => [{ at: new Date().toLocaleTimeString(), kind: e.event!, text: e.text ?? '' }, ...s].slice(0, 60));
  }), []);
  useEffect(() => {   // the stage says who is on it (and whether it has a mic) so typed words reach the right character
    const on = (m: MessageEvent) => {
      if (m.data?.[STAGE] !== 'who') return;
      who.current = m.data.who ?? {};
      if (typeof m.data.mic === 'boolean') setMic(m.data.mic);
    };
    addEventListener('message', on); return () => removeEventListener('message', on);
  }, []);

  if (!cfg) return <div className="loading">Loading…</div>;
  const tabs = ['Agentic', ...cfg.tabs.map(t => t.name)];
  const send = async (text: string) => {
    setChat(c => sent(c, text));
    if (!(await say(text, who.current))) setChat(c => onEvent(onEvent(c, { event: 'status', text: 'error: the agent is not ready yet' }), { event: 'done' }));
  };

  return (
    <div className="app">
      <header className="bar">
        <div className="brand"><i />{cfg.title}</div>
        <div className="pill"><span className={`dot ${(h?.ready ?? (!!h?.brain && h.brain !== 'scripted')) ? 'ok' : ''}`} />{h?.brain ?? 'Connecting…'}</div>
      </header>
      <main className={`panes ${cfg.stage ? 'with-stage' : ''}`}>
        {cfg.stage ? <section className="pane stage"><iframe ref={stage} src={cfg.stage} allow="microphone; camera; autoplay" title="Stage" /></section> : null}
        <section className="pane"><Chat name={cfg.name} chat={chat} suggestions={cfg.suggestions} mic={mic}
          onSend={send} onStop={() => { speaker.stop(); interrupt(who.current); }}
          onNew={() => { speaker.stop(); interrupt(who.current); setChat(empty); }}
          onMic={() => stage.current?.contentWindow?.postMessage({ [STAGE]: 'mic' }, '*')} /></section>
        <aside className="pane side">
          <nav className="tabs">{tabs.map(t => <button key={t} className={t === tab ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>)}</nav>
          {tab === 'Agentic' ? (
            <div className="agentic">
              <h3>Agent</h3>
              <dl>
                <dt>Brain</dt><dd>{h?.brain ?? '—'}</dd>
                <dt>Voice</dt><dd>{h?.voice ?? '—'}</dd>
                <dt>Hearing</dt><dd>{h?.hearing || (h?.ears ? 'on' : '—')}</dd>
                {h?.why ? <><dt>Why</dt><dd>{h.why}</dd></> : null}
              </dl>
              <h3>Activity</h3>
              <ol className="activity">{seen.length ? seen.map((s, i) => <li key={i}><time>{s.at}</time><b>{s.kind}</b> {s.text}</li>) : <li className="dim">Nothing yet.</li>}</ol>
            </div>
          ) : <iframe className="tab-page" src={cfg.tabs.find(t => t.name === tab)?.url} title={tab} />}
        </aside>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
