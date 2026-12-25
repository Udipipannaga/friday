import { useEffect, useRef, useState } from 'react';
import { QUICK_PROMPTS } from './mediaPrompts';
import './media-studio.css';

type Kind = 'image' | 'video';
type Aspect = 'square' | 'portrait' | 'landscape';
type Provider = {configured: boolean; provider: string; model: string};
type StudioStatus = {enabled: boolean; image: Provider; video: Provider};
type MediaResult = {kind: Kind; model: string; mime_type: string; data: string};

async function studioApi<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api/media/' + path, {
    method, credentials: 'include',
    headers: {'Content-Type': 'application/json', 'X-Friday-Request': '1'},
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check the input.');
  return data as T;
}

export function MediaStudio() {
  const [status, setStatus] = useState<StudioStatus | null>(null);
  const [kind, setKind] = useState<Kind>('image');
  const [aspect, setAspect] = useState<Aspect>('landscape');
  const [prompt, setPrompt] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<{kind: Kind; model: string; url: string} | null>(null);
  const currentUrl = useRef<string | null>(null);
  const activeRef = useRef(true);
  const submitting = useRef(false);
  useEffect(() => {
    activeRef.current = true;
    studioApi<StudioStatus>('status').then(data => {if (activeRef.current) setStatus(data);}).catch(err => {if (activeRef.current) setError(err.message);});
    return () => {activeRef.current = false; if (currentUrl.current) URL.revokeObjectURL(currentUrl.current);};
  }, []);
  function switchKind(next: Kind) {
    if (busy) return;
    setKind(next); setConfirmed(false);
    if (next === 'video' && aspect === 'square') setAspect('landscape');
  }
  async function generate(e: React.FormEvent) {
    e.preventDefault();
    if (submitting.current || !confirmed || !status?.[kind].configured || !prompt.trim()) return;
    submitting.current = true;
    setBusy(true); setConfirmed(false); setError('');
    try {
      const output = await studioApi<MediaResult>('generate', 'POST', {kind, aspect, prompt, confirmed: true});
      if (!activeRef.current) return;
      if (output.kind !== kind || output.mime_type !== (kind === 'image' ? 'image/png' : 'video/mp4')) throw new Error('Unexpected media format.');
      const bytes = Uint8Array.from(atob(output.data), c => c.charCodeAt(0));
      if (currentUrl.current) URL.revokeObjectURL(currentUrl.current);
      currentUrl.current = URL.createObjectURL(new Blob([bytes], {type: output.mime_type}));
      setResult({kind: output.kind, model: output.model, url: currentUrl.current});
    } catch (err) {
      if (activeRef.current) setError(err instanceof Error ? err.message : 'Generation failed. Check provider usage before retrying.');
    } finally {
      submitting.current = false;
      if (activeRef.current) setBusy(false);
    }
  }
  return <section className="content-page media-studio">
    <p className="eyebrow">FRIDAY / CREATIVE WORKSPACE</p>
    <h1>Media studio</h1>
    <p className="muted">Turn a visual idea into an image or a short video with an optional, paid cloud provider. No local GPU model is required.</p>
    <div className="media-tabs" role="group" aria-label="Media type">
      <button type="button" aria-pressed={kind === 'image'} disabled={busy} onClick={() => switchKind('image')}>Image</button>
      <button type="button" aria-pressed={kind === 'video'} disabled={busy} onClick={() => switchKind('video')}>Video</button>
    </div>
    {status && !status[kind].configured && <div className="notice">Studio provider not configured. Set <code>FRIDAY_MEDIA_ENABLED</code> and the corresponding {kind === 'image' ? 'image' : 'video'} key in the server .env, then restart. Nothing will be generated until enabled.</div>}
    <article className="settings-card media-grid">
      <form onSubmit={generate}>
        <h2>Describe your scene</h2>
        <div className="media-presets" aria-label="Prompt presets">{QUICK_PROMPTS.map(item => <button type="button" key={item.label} disabled={busy} onClick={() => {setPrompt(p => (p ? p + ', ' : '') + item.prompt); setConfirmed(false);}}>{item.label}</button>)}</div>
        <textarea aria-label="Media prompt" rows={6} maxLength={4000} value={prompt} disabled={busy} onChange={e => {setPrompt(e.target.value); setConfirmed(false);}} placeholder="Subject, lighting, style, atmosphere, camera movement…"/>
        <label>Aspect ratio<select value={aspect} disabled={busy} onChange={e => {setAspect(e.target.value as Aspect); setConfirmed(false);}}>
          {kind === 'image' && <option value="square">Square</option>}<option value="landscape">Landscape</option><option value="portrait">Portrait</option>
        </select></label>
        <p className="small muted">{kind === 'image' ? 'One low-quality PNG.' : 'One 3-second 720p clip, with silence requested.'} Results last until you leave this view. Download to keep them.</p>
        <label className="media-confirm"><input type="checkbox" checked={confirmed} disabled={busy || !status?.[kind].configured} onChange={e => setConfirmed(e.target.checked)}/>Send this prompt to {status?.[kind].provider ?? (kind === 'image' ? 'OpenAI' : 'Google Gemini')} and accept any associated API charges. No files or private chat history are sent.</label>
        <button className="primary" disabled={!status?.[kind].configured || !confirmed || !prompt.trim() || busy}>{busy ? 'Generating…' : 'Generate ' + kind}</button>
      </form>
      <div className="media-preview">
        <h2>Result</h2>
        {result ? <>{result.kind === 'image' ? <img src={result.url} alt="Generated visual"/> : <video src={result.url} controls playsInline/>}<p className="small muted">{result.model}</p><a className="button" href={result.url} download={result.kind === 'image' ? 'friday-image.png' : 'friday-video.mp4'}>Download ↓</a></> : <p className="muted">Your generated media will appear here.</p>}
      </div>
    </article>
    {busy && <p role="status">Awaiting the provider. Do not resubmit while it is running.</p>}
    {error && <div className="notice error" role="alert">{error}</div>}
    <p className="small muted">Prompt presets adapted from <a href="https://github.com/Anil-matcha/Open-Generative-AI" target="_blank" rel="noreferrer noopener">Open Generative AI</a> (MIT). Provider access and pricing vary; no unlimited free model access is included.</p>
  </section>;
}
