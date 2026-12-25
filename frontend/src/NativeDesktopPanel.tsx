import {useEffect, useState} from 'react';
import {OpenUltronPanel} from './OpenUltronPanel';
import {VoiceControls} from './Voice';
import {VoiceInputChoice} from './LocalVoice';

type Status = {enabled: boolean; mode: string; live_tested: boolean; commands: string[]};
type Step = {app: string; text: string; action: string; filename: string; url: string};
type Preview = Step & {token: string; expires_in: number};
type Result = {app: string; action: string; launch_requested: boolean; characters_saved?: number; scratch_path?: string; editor?: string; code_source?: string; code_executed?: boolean; elapsed_ms: number; url?: string; verified_app_output: boolean};

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch('/api/desktop/native/' + path, {method: body === undefined ? 'GET' : 'POST', credentials: 'include',
    headers: {'Content-Type':'application/json','X-Friday-Request':'1'}, body:body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Native desktop request failed.');
  return data as T;
}
function describe(step: Step) {
  if (step.action === 'website') return 'Open ' + step.url + ' in the default browser';
  if (step.action === 'scratch_note') return 'Create a new scratch note and open Notepad';
  if (step.action === 'code_file') return 'Create ' + step.filename + ' and open the editor (no execution)';
  return 'Open ' + step.app;
}
type EngineReadiness={enabled:boolean; runtime_installed:boolean; source_available:boolean; bridge_available:boolean; mode:string; live_control:boolean};
type EngineResult={connected:boolean; engine:string; tools:string[]; completed?:boolean; planned_lines?:string[]; input_executed:boolean; screen_capture:boolean; provider:string};
function FreefallEnginePanel(){
  const [readiness,setReadiness]=useState<EngineReadiness|null>(null);
  const [answer,setAnswer]=useState<EngineResult|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const refresh=async()=>{
    try{
      const r=await fetch('/api/desktop/freefall/status',{credentials:'include'});
      if(!r.ok)throw new Error('Freefall status unavailable.');
      setReadiness(await r.json());
    }catch(e){setError((e as Error).message);}
  };
  useEffect(()=>{void refresh();},[]);
  const act=async(operation:'check'|'demo')=>{
    setBusy(true);setError('');setAnswer(null);
    try{
      const r=await fetch('/api/desktop/freefall/'+operation,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json','X-Friday-Request':'1'},body:'{}'});
      const data=await r.json();
      if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'Freefall bridge failed.');
      setAnswer(data);
    }catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  };
  const ready=readiness?.enabled&&readiness.runtime_installed&&readiness.source_available&&readiness.bridge_available;
  return <section className="settings-card">
    <h3>Freefall engine · local MCP</h3>
    <p className="muted">Complete upstream source is pinned. The private runtime connects through its real MCP SDK. This preview uses a simulated desktop and scripted offline demo; no real screen, microphone, paid provider or OS input.</p>
    <p>Runtime: {readiness?.runtime_installed?'Installed':'Not installed'} · Source: {readiness?.source_available?'Available':'Missing'} · Mode: synthetic dry run</p>
    {!readiness?.enabled&&<p>To enable on the local Windows preview, set <code>FRIDAY_FREEFALL_ENGINE_ENABLED=true</code> and restart FRIDAY.</p>}
    {error&&<p role="alert" className="notice error">{error}</p>}
    <button onClick={()=>void refresh()} disabled={busy}>Refresh status</button>{' '}
    <button disabled={!ready||busy} onClick={()=>void act('check')}>Check MCP connection</button>{' '}
    <button disabled={!ready||busy} onClick={()=>void act('demo')}>{busy?'Working…':'Run offline simulation'}</button>
    {answer&&<div role="status"><strong>{answer.engine} connected · {answer.tools.length} MCP tools</strong>
      <p>{answer.completed?'Offline simulation completed. No real input executed.':'MCP tool discovery passed.'}</p>
      {answer.planned_lines&&<pre style={{whiteSpace:'pre-wrap'}}>{answer.planned_lines.join('\n')}</pre>}
      <details><summary>Available upstream tools</summary><ul>{answer.tools.map(tool=><li key={tool}>{tool}</li>)}</ul></details>
    </div>}
    <p className="small muted">Live Freefall control and real model connection are not enabled in this preview.</p>
  </section>;
}

export function NativeDesktopPanel() {
  const [status, setStatus] = useState<Status | null>(null);
  const [command, setCommand] = useState('');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [guide, setGuide] = useState<Step[]>([]);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    try {setStatus(await request<Status>('status'));setError('');}
    catch(e){setError((e as Error).message);}
  };
  useEffect(() => {void refresh();}, []);
  const change = (text: string) => {setCommand(text);setGuide([]);setResult(null);};
  const lines = command.split('\n').map(s => s.trim()).filter(Boolean);
  const review = async (one: string) => {
    setBusy(true);setError('');setPreview(null);setResult(null);
    try {setPreview(await request<Preview>('preview',{command:one}));}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  };
  const plan = async () => {
    setBusy(true);setError('');setGuide([]);setResult(null);
    try {setGuide((await request<{steps:Step[]}>('guide',{commands:lines})).steps);}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  };
  const cancel = async () => {
    if(!preview)return;
    const token=preview.token;setPreview(null);setBusy(true);
    try{await request('cancel',{token});}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  };
  const run = async () => {
    if(!preview)return;
    const token=preview.token;setPreview(null);setBusy(true);setError('');
    try{setResult(await request<Result>('confirm',{token}));}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  };
  return <article className="settings-card">
    <h2>FRIDAY Native Desktop Agent (preview)</h2>
    <p className="muted">Freefall-inspired instant commands and guide mode. Local Windows only. Preview every action before execution. No model, silent screen capture, arbitrary clicking or shell execution.</p>
    {error&&<p role="alert" className="notice error">{error}</p>}
    {!status?.enabled?<><p>Disabled. Set <code>FRIDAY_NATIVE_DESKTOP_ENABLED=true</code> in the local Windows backend environment and restart FRIDAY.</p><button onClick={()=>void refresh()}>Refresh</button></>:<>
      <label>Command<textarea value={command} rows={3} maxLength={1500} disabled={busy||!!preview} onChange={e=>change(e.target.value)} placeholder="open Google&#10;open YouTube&#10;create Python hello world"/></label>
      <VoiceInputChoice disabled={busy||!!preview} conversationId="native-desktop" onDraft={text=>change(text.slice(0,300))}><VoiceControls disabled={busy||!!preview} onTranscript={text=>change(text.slice(0,300))} conversationId="native-desktop"/></VoiceInputChoice>
      <p className="small muted">Choose one command or use up to five lines in guide mode. English grammar, Unicode literal text. Dictation depends on your chosen engine; review it before acting. Never enter secrets.</p>
      <div className="prompt-chips">{status.commands.map(s=><button key={s} disabled={busy||!!preview} onClick={()=>change(s)}>{s}</button>)}</div>
      <p><button disabled={busy||!!preview||lines.length!==1} onClick={()=>void review(lines[0])}>Preview command</button>{' '}<button disabled={busy||!!preview||!lines.length||lines.length>5} onClick={()=>void plan()}>Guide only (dry run)</button></p>
      {!!guide.length&&<div>
        <h3>Guide plan (nothing executed)</h3>
        <ol>{guide.map((step,index)=><li key={index}><strong>{describe(step)}</strong>{step.text&&<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{step.text}</pre>}<button disabled={busy||!!preview} onClick={()=>void review(lines[index])}>Preview this step</button></li>)}</ol>
        <p className="small muted">No automatic execution. Confirm individual steps after inspecting them.</p>
      </div>}
      {preview&&<div>
        <p><strong>{describe(preview)}</strong></p>
        {preview.text&&<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.text}</pre>}
        {preview.action==='code_file'&&<p>Python syntax checked. This is a built-in example or literal user code, not an AI-generated program. Saved to a unique scratch file; never executed. VS Code if installed, otherwise Notepad.</p>}
        {preview.action==='scratch_note'&&<p>Creates a unique file instead of typing into an existing Notepad document. Your other documents are not touched.</p>}
        <p>Expires in {preview.expires_in} seconds. No sending, payment, deletion, or shell command.</p>
        <button type="button" className="primary" disabled={busy} onClick={()=>void run()}>Confirm and run</button>{' '}<button type="button" disabled={busy} onClick={()=>void cancel()}>Cancel</button>
      </div>}
      {result&&<div role="status">
        <p>{result.launch_requested?'Launch requested. Verify the visible Windows result.':'No app launch confirmed.'} Local dispatch: {result.elapsed_ms} ms.</p>
        {result.url&&<p>Destination: {result.url}</p>}
        {result.scratch_path&&<><p>New scratch file: <code>{result.scratch_path}</code></p><p>{result.characters_saved} characters saved. {result.editor? 'Editor: '+result.editor+'.':''} {result.code_executed===false?'Code not executed.':''}</p></>}
      </div>}
    </>}
    <FreefallEnginePanel/>
    <OpenUltronPanel/>
    <p className="small muted">Calculator and Notepad launch verified in the previous Windows build. New commands require their own real device verification. <a href="https://github.com/walidboulanouar/freefall" target="_blank" rel="noreferrer noopener">Freefall (MIT)</a></p>
  </article>;
}
