import {useEffect, useState} from 'react';
import {VoiceControls} from './Voice';
import {VoiceInputChoice} from './LocalVoice';

type Status = {enabled: boolean; mode: string; live_tested: boolean; commands: string[]};
type Preview = {token: string; app: string; text: string; expires_in: number; requires_focus: boolean};
type Result = {app: string; launch_requested: boolean; characters_sent: number; verified_app_output: boolean};

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch('/api/desktop/native/' + path, {method: body === undefined ? 'GET' : 'POST', credentials: 'include',
    headers: {'Content-Type': 'application/json', 'X-Friday-Request': '1'}, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Native desktop request failed.');
  return data as T;
}

export function NativeDesktopPanel() {
  const [status, setStatus] = useState<Status | null>(null);
  const [command, setCommand] = useState('');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    try { setStatus(await request<Status>('status')); setError(''); }
    catch (e) {setError((e as Error).message);}
  };
  useEffect(() => {void refresh();}, []);
  const review = async () => {
    setBusy(true); setError(''); setPreview(null); setResult(null);
    try {setPreview(await request<Preview>('preview', {command}));}
    catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  };
  const run = async () => {
    if (!preview) return;
    const token = preview.token; setPreview(null); setBusy(true); setError('');
    try {setResult(await request<Result>('confirm', {token}));}
    catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  };
  return <article className="settings-card">
    <h2>FRIDAY Native Desktop (preview)</h2>
    <p className="muted">Adapted from Freefall’s instant-command and Windows input design. No model call or screen upload for these commands. Only local Windows, owner-confirmed, and allowlisted actions.</p>
    {error && <p role="alert" className="notice error">{error}</p>}
    {!status?.enabled ? <><p>Disabled. Set <code>FRIDAY_NATIVE_DESKTOP_ENABLED=true</code> in the local Windows backend environment and restart FRIDAY. It never works on the hosted Linux instance.</p><button onClick={() => void refresh()}>Refresh</button></> : <>
      <label>Command<input value={command} maxLength={300} disabled={busy} onChange={e => {setCommand(e.target.value);setPreview(null);}} placeholder="Open Notepad and type hello"/></label>
      <VoiceInputChoice disabled={busy} conversationId="native-desktop" onDraft={text => {setCommand(text.slice(0,300));setPreview(null);}}><VoiceControls disabled={busy} onTranscript={text => {setCommand(text.slice(0,300));setPreview(null);}} conversationId="native-desktop"/></VoiceInputChoice>
      <p className="small muted">Dictation depends on your browser and can use its speech service. Review the transcript before running. English command grammar only; the text payload may be Unicode. Do not dictate passwords, PINs or private information.</p>
      <p><button disabled={busy || !command.trim()} onClick={() => void review()}>Preview command</button></p>
      {preview && <div>
        <p>Launch: <strong>{preview.app}</strong></p>
        {preview.text && <><p>Type this literal text into foreground Windows Notepad only:</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.text}</pre><p>Keep Notepad in front. Press Escape or switch focus to stop typing. Some text may already be entered when stopped.</p></>}
        <p>Expires in {preview.expires_in} seconds. No sending, clicking, payment, deletion or shell command.</p>
        <button type="button" className="primary" disabled={busy} onClick={() => void run()}>Confirm and run</button>{' '}<button type="button" onClick={() => setPreview(null)}>Cancel</button>
      </div>}
      {result && <p role="status">Launch requested for {result.app}. {result.characters_sent} characters sent. Confirm the result in Windows; app output has not been verified.</p>}
    </>}
    <p className="small muted">Real Windows desktop execution has not been verified. <a href="https://github.com/walidboulanouar/freefall" target="_blank" rel="noreferrer noopener">Freefall (MIT)</a></p>
  </article>;
}
