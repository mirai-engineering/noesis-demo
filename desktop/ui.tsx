import {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import type {Desktop, Result, Snapshot} from './contract';
import './style.css';

declare global { interface Window { prospects: Desktop } }

function App() {
  const [state, setState] = useState<Snapshot>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [thesis, setThesis] = useState('ai for healthcare');
  async function run(message: string, action: () => Promise<Result>) {
    setBusy(message); setError('');
    try {
      const result = await action();
      if ('error' in result) setError(result.error);
      else setState(result.state);
    } catch { setError('Could not reach the desktop process.'); }
    finally { setBusy(''); }
  }
  useEffect(() => {void run('Loading…', window.prospects.status);}, []);
  const count = Math.min(10, (state?.total ?? 0) - (state?.evaluated ?? 0));
  return <main>
    <header><small>LOCAL OUTREACH</small><h1>LinkedIn Prospects</h1><p>Import your connections and rank them against a search term.</p></header>
    <section>
      <h2>Connections</h2>
      <button disabled={!!busy} onClick={() => {
        if (!state?.label || confirm('Replace this import and its saved scores?')) void run('Importing…', window.prospects.importCsv);
      }}>Choose LinkedIn CSV</button>
      {state?.label && <p>{state.label} · {state.evaluated} of {state.total} evaluated</p>}
    </section>
    <section><h2>Evaluate</h2>
      <form onSubmit={event => {event.preventDefault(); void run('Analyzing batch…', () => window.prospects.evaluate(thesis));}}>
        <label>Search term<textarea value={thesis} onChange={event => setThesis(event.target.value)} maxLength={800} required disabled={!!busy}/></label>
        {state?.enabled ? <p>Each person makes two requests via OpenRouter ({state.model}): a summary, then a score. The app computes 10×alignment + 6×evidence + 4×ability. Company, title, the search term, and the summary may be sent. Names, emails, and profile URLs stay local. Requests may incur charges.</p>
          : <p>Set <code>OR_API_KEY</code> and <code>OR_MODEL</code> before starting to enable scoring.</p>}
        <button disabled={!state?.enabled || !count || !!busy || !thesis.trim()}>{count ? `Analyze next ${count}` : 'Analyze batch'}</button>
      </form>
      {busy && <p role="status">{busy}</p>}{error && <p role="alert">{error}</p>}
    </section>
    <section><h2>Ranked prospects</h2>
      {!state?.picks.length ? <p>No scores yet.</p> : <ol>{state.picks.map((pick, i) => <li key={i}>
        <strong>{pick.score}/100 · {pick.name || 'Unnamed contact'}</strong>
        <div>{[pick.role, pick.company].filter(Boolean).join(' · ')}</div><p>{pick.reason}</p>
      </li>)}</ol>}
    </section>
  </main>;
}
createRoot(document.getElementById('root')!).render(<App/>);
