import {useEffect, useState} from 'react';
import {NativeDesktopPanel} from './NativeDesktopPanel';

type Connector = {supported: boolean; installed: boolean; enabled: boolean; mode: string; source: string; live_tested: boolean; task: unknown; error?: string};

async function desktopApi<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api/desktop' + path, {method, credentials: 'include',
    headers: {'Content-Type': 'application/json', 'X-Friday-Request': '1'},
    body: body === undefined ? undefined : JSON.stringify(body)});
  const value = await response.json();
  if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : 'Desktop connector failed.');
  return value as T;
}

export function DesktopPanel() {
  const [state, setState] = useState<Connector | null>(null);
  const [app, setApp] = useState('');
  const [observation, setObservation] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    try {setState(await desktopApi<Connector>('/status')); setError('');}
    catch (cause) {setError((cause as Error).message);}
  };
  useEffect(() => {void refresh();}, []);
  const observe = async () => {
    setBusy(true); setError(''); setObservation('');
    try {
      const result = await desktopApi<{text: string}>('/observe', 'POST', {app: app.trim()});
      setObservation(result.text || 'No desktop text was returned.');
    } catch (cause) {setError((cause as Error).message);}
    finally {setBusy(false);}
  };
  return <section className="content-page settings-page">
    <p className="eyebrow">WINDOWS DESKTOP / LOCAL BRIDGE</p><h1>Desktop</h1>
    <NativeDesktopPanel/>
    <article className="settings-card">
      <h2>openSkydive connector</h2>
      <p>{state?.enabled ? 'Ready for a read-only desktop inspection.' : 'Not connected to this FRIDAY process.'}</p>
      <p className="muted">This connector reads the local Windows desktop through openSkydive’s MCP interface. It does not click, type, send, pay, or run model-written code.</p>
      {state && <p className="small muted">Windows: {state.supported ? 'yes' : 'no'} · Installed: {state.installed ? 'yes' : 'no'} · Enabled: {state.enabled ? 'yes' : 'no'} · Mode: {state.mode}</p>}
      {state?.error && <p role="alert" className="notice error">{state.error}</p>}
      {error && <p role="alert" className="notice error">{error}</p>}
      <button type="button" onClick={() => void refresh()}>Refresh connection</button>
    </article>
    {state?.enabled ? <article className="settings-card">
      <h2>Inspect a window</h2>
      <p className="muted">Leave the app name blank to inspect the current desktop. The accessibility text is returned only to this owner session and is not saved by FRIDAY. Check the screen for private information first.</p>
      <label>App name (optional)<input value={app} maxLength={80} onChange={event => setApp(event.target.value)} placeholder="Notepad"/></label>
      <p><button type="button" className="primary" disabled={busy} onClick={() => void observe()}>{busy ? 'Reading…' : 'Read desktop'}</button></p>
      {observation && <pre style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>{observation}</pre>}
    </article> : <article className="settings-card">
      <h2>Connect this Windows PC</h2>
      <p>Install <a href="https://github.com/ThinkFlowLab/openSkydive" target="_blank" rel="noreferrer noopener">openSkydive</a>, start it, and enable “Let other agents use openSkydive (MCP)” in its Privacy and safety settings. Set <code>FRIDAY_DESKTOP_ENABLED=true</code> in this PC’s local FRIDAY <code>backend/.env</code>, then restart local FRIDAY.</p>
      <p className="small muted">The hosted VPS cannot access your laptop through localhost. Voice control remains in the openSkydive desktop app until FRIDAY’s paired-device relay and per-step approvals are built and tested.</p>
    </article>}
  </section>;
}

