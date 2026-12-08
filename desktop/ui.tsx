import {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import type {Desktop, Result, Snapshot} from './contract';
import './style.css';

declare global { interface Window { leads: Desktop } }

const DEFAULT_RUBRIC = 'Score higher when the person currently buys, builds, or implements software. A matching title alone is not enough; the company should be a plausible customer.';

function App() {
  const [state, setState] = useState<Snapshot>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [rubric, setRubric] = useState(DEFAULT_RUBRIC);
  async function run(message: string, action: () => Promise<Result>) {
    setBusy(message); setError('');
    try {
      const result = await action();
      if ('error' in result) setError(result.error);
      else setState(result.state);
    } catch { setError('Could not reach the desktop process.'); }
    finally { setBusy(''); }
  }
  useEffect(() => {void run('Loading…', window.leads.status);}, []);
  const count = Math.min(10, (state?.total ?? 0) - (state?.evaluated ?? 0));
  return <main>
    <header><small>LOCAL LEADS</small><h1>Lead generator</h1><p>Score the sample leads against a rubric you write.</p></header>
    <section>
      <h2>Leads</h2>
      {state?.label && <p>{state.label} · {state.evaluated} of {state.total} scored</p>}
    </section>
    <section><h2>Rubric</h2>
      <form onSubmit={event => {event.preventDefault(); void run('Scoring batch…', () => window.leads.evaluate(rubric));}}>
        <label>Rubric<textarea value={rubric} onChange={event => setRubric(event.target.value)} maxLength={2000} required disabled={!!busy}/></label>
        {state?.enabled ? <p>Each lead makes two OpenRouter requests ({state.model}): an analysis, then an evaluation of that analysis against your rubric. The model returns the score and the reason. Company and title may be sent. Names stay local. Requests may incur charges.</p>
          : <p>Set <code>OR_API_KEY</code> and <code>OR_MODEL</code> before starting to enable scoring.</p>}
        <button disabled={!state?.enabled || !count || !!busy || !rubric.trim()}>{count ? `Score next ${count}` : 'Score batch'}</button>
      </form>
      {busy && <p role="status">{busy}</p>}{error && <p role="alert">{error}</p>}
    </section>
    <section><h2>Ranked leads</h2>
      {!state?.picks.length ? <p>No scores yet.</p> : <ol>{state.picks.map((pick, i) => <li key={i}>
        <strong>{pick.score}/100 · {pick.name || 'Unnamed lead'}</strong>
        <div>{[pick.role, pick.company].filter(Boolean).join(' · ')}</div><p>{pick.reason}</p>
      </li>)}</ol>}
    </section>
  </main>;
}
createRoot(document.getElementById('root')!).render(<App/>);
