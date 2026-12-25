import {useEffect, useRef, useState} from 'react';
import {FreefallTeachPanel} from './FreefallTeachPanel';
import {createPortal} from 'react-dom';
import {VoiceInputChoice} from './LocalVoice';
import './freefall-float.css';

type NativeStatus={enabled:boolean;mode:string;live_tested:boolean;commands:string[];execution_pointer?:boolean};
type Step={app:string;text:string;action:string;filename:string;url:string};
type Preview=Step&{token:string;expires_in:number};
type Result={app:string;action:string;launch_requested:boolean;characters_saved?:number;scratch_path?:string;editor?:string;code_source?:string;code_executed?:boolean;elapsed_ms:number;url?:string;verified_app_output:boolean;execution_pointer_shown?:boolean;execution_pointer_finished?:boolean;target_window_verified?:boolean;pointer_injected_input?:boolean};
type EngineReadiness={enabled:boolean;runtime_installed:boolean;source_available:boolean;bridge_available:boolean;mode:string;live_control:boolean};
type EngineResult={connected:boolean;engine:string;tools:string[];completed?:boolean;planned_lines?:string[];input_executed:boolean;screen_capture:boolean;provider:string};
type Visibility='hidden'|'pill'|'open';

async function request<T>(group:'native'|'freefall',path:string,body?:unknown,keepalive=false):Promise<T>{
  const response=await fetch('/api/desktop/'+group+'/'+path,{
    method:body===undefined?'GET':'POST',credentials:'include',
    headers:{'Content-Type':'application/json','X-Friday-Request':'1'},
    body:body===undefined?undefined:JSON.stringify(body),keepalive
  });
  const data=await response.json().catch(()=>({detail:'Desktop service returned an invalid response.'}));
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Desktop request failed.');
  return data as T;
}
function describe(step:Step){
  if(step.action==='website')return 'Open '+step.url+' in the default browser';
  if(step.action==='scratch_note')return 'Create a new scratch note and open Notepad';
  if(step.action==='code_file')return 'Create '+step.filename+' and open the editor (no execution)';
  return 'Open '+step.app;
}
function Spark(){
  return <svg viewBox="0 0 24 24" width="24" height="24" fill="none" aria-hidden="true">
    <path d="M12 2v7m0 6v7M2 12h7m6 0h7M5 5l4.5 4.5m5 5L19 19M19 5l-4.5 4.5m-5 5L5 19" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round"/>
    <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.65"/>
  </svg>;
}
export function FreefallFloat(){
  const [visibility,setVisibility]=useState<Visibility>('pill');
  const [tab,setTab]=useState<'command'|'simulation'|'teach'>('command');
  const [native,setNative]=useState<NativeStatus|null>(null);
  const [engine,setEngine]=useState<EngineReadiness|null>(null);
  const [command,setCommand]=useState('');
  const [preview,setPreview]=useState<Preview|null>(null);
  const [expiresAt,setExpiresAt]=useState(0);
  const [remaining,setRemaining]=useState(0);
  const [guide,setGuide]=useState<{step:Step;command:string}[]>([]);
  const [result,setResult]=useState<Result|null>(null);
  const [simulation,setSimulation]=useState<EngineResult|null>(null);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [statusError,setStatusError]=useState('');
  const [notice,setNotice]=useState('');
  const [voice,setVoice]=useState(false);
  const [popupTarget,setPopupTarget]=useState<HTMLElement|null>(null);
  const popup=useRef<{window:Window;cleanup:()=>void}|null>(null);
  const surfaceEpoch=useRef(0);
  const pending=useRef<string|null>(null);
  const mounted=useRef(true);
  const locked=useRef(false);
  const input=useRef<HTMLTextAreaElement|null>(null);
  const openButton=useRef<HTMLButtonElement|null>(null);
  const ready=!!(engine?.enabled&&engine.runtime_installed&&engine.source_available&&engine.bridge_available);
  const disabled=!!busy||!!preview;

  const refresh=async()=>{
    const [n,f]=await Promise.allSettled([request<NativeStatus>('native','status'),request<EngineReadiness>('freefall','status')]);
    if(!mounted.current)return;
    setNative(n.status==='fulfilled'?n.value:null);
    setEngine(f.status==='fulfilled'?f.value:null);
    setStatusError(n.status==='rejected'||f.status==='rejected'?'Some local status checks failed. Refresh after signing in to the Windows owner preview.':'');
  };
  useEffect(()=>{
    mounted.current=true;void refresh();
    return()=>{
      mounted.current=false;surfaceEpoch.current++;
      const child=popup.current;popup.current=null;
      if(child){child.cleanup();if(!child.window.closed)child.window.close();}
      const token=pending.current;pending.current=null;
      if(token)void request('native','cancel',{token},true).catch(()=>{});
    };
  },[]);
  useEffect(()=>{
    if(!preview)return;
    const update=()=>setRemaining(Math.max(0,Math.ceil((expiresAt-Date.now())/1000)));
    update();const t=window.setInterval(update,250);
    return()=>window.clearInterval(t);
  },[preview,expiresAt]);
  useEffect(()=>{
    if(visibility==='open'&&tab==='command'&&!preview)input.current?.focus();
  },[visibility,tab,preview,popupTarget]);

  async function act(label:string,fn:()=>Promise<void>){
    if(locked.current)return;
    locked.current=true;setBusy(label);setError('');setNotice('');
    try{await fn();}
    catch(cause){if(mounted.current)setError((cause as Error).message);}
    finally{locked.current=false;if(mounted.current)setBusy('');}
  }
  function change(text:string){
    setCommand(text);setGuide([]);setResult(null);setError('');setNotice('');
  }
  function draft(text:string){
    const cleaned=text.trim();
    const spoken=/^open (calculator|notepad|google|youtube|vs code|vscode|visual studio code)[.!?]?$/i.exec(cleaned);
    change((spoken?'open '+spoken[1]:cleaned).slice(0,300));
  }
  const lines=command.split('\n').map(line=>line.trim()).filter(Boolean);
  async function review(one:string){
    await act('Preparing preview',async()=>{
      setResult(null);
      const epoch=surfaceEpoch.current;
      const p=await request<Preview>('native','preview',{command:one});
      if(!mounted.current||epoch!==surfaceEpoch.current){if(typeof p.token==='string')void request('native','cancel',{token:p.token},true).catch(()=>{});return;}
      if(typeof p.token!=='string'||!Number.isFinite(p.expires_in))throw new Error('Invalid confirmation response.');
      pending.current=p.token;setExpiresAt(Date.now()+p.expires_in*1000);
      setRemaining(p.expires_in);setPreview(p);setVoice(false);
    });
  }
  async function buildGuide(){
    await act('Preparing guide',async()=>{
      const data=await request<{steps:Step[]}>('native','guide',{commands:lines});
      if(!mounted.current)return;
      setGuide(data.steps.map((step,index)=>({step,command:lines[index]})));
      setResult(null);setVoice(false);
    });
  }
  async function endPreview(){
    const token=pending.current;pending.current=null;
    setPreview(null);setRemaining(0);
    if(token)await request('native','cancel',{token},true);
  }
  async function cancel(){
    await act('Cancelling',async()=>{await endPreview();setNotice('Preview cancelled. Nothing executed.');});
  }
  async function confirm(){
    if(!preview||remaining<=0||pending.current!==preview.token)return;
    await act('Dispatching approved command',async()=>{
      const token=pending.current;pending.current=null;setPreview(null);setRemaining(0);
      if(!token)return;
      setResult(await request<Result>('native','confirm',{token}));
    });
  }
  async function dismiss(next:Visibility){
    await act('Closing',async()=>{
      try{await endPreview();}
      finally{
        surfaceEpoch.current++;setVoice(false);setVisibility(next);
        const child=popup.current;popup.current=null;
        if(child){child.cleanup();if(!child.window.closed)child.window.close();}
        setPopupTarget(null);openButton.current?.focus();
      }
    });
  }
  async function simulate(operation:'check'|'demo'){
    await act(operation==='check'?'Checking MCP':'Running offline simulation',async()=>{
      setSimulation(null);
      const data=await request<EngineResult>('freefall',operation,{});
      if(mounted.current)setSimulation(data);
    });
  }
  function open(){
    if(popup.current&&!popup.current.window.closed){popup.current.window.focus();return;}
    setVisibility('open');setError('');setNotice('');void refresh();
  }
  function popOut(){
    if(locked.current||pending.current||popup.current)return;
    const win=window.open('','_blank','popup=yes,width=460,height=700,resizable=yes,scrollbars=yes');
    if(!win){setError('The pop-out window was blocked. The in-app command bar is still available.');return;}
    try{
      win.document.title='FRIDAY / Freefall';
      win.document.documentElement.lang='en';
      win.document.body.classList.add('ff-popout');
      const meta=win.document.createElement('meta');meta.name='viewport';meta.content='width=device-width, initial-scale=1';win.document.head.append(meta);
      for(const node of document.head.querySelectorAll('link[rel="stylesheet"], style')){
        const copy=node.cloneNode(true) as HTMLElement;
        if(node instanceof HTMLLinkElement)(copy as HTMLLinkElement).href=node.href;
        win.document.head.append(copy);
      }
      let timer=0;
      function cleanup(){win?.removeEventListener('pagehide',externalClose);window.clearInterval(timer);}
      function externalClose(){
        if(popup.current?.window!==win)return;
        popup.current=null;cleanup();surfaceEpoch.current++;
        const token=pending.current;pending.current=null;
        if(token)void request('native','cancel',{token},true).catch(()=>{});
        if(mounted.current){setPreview(null);setRemaining(0);setVoice(false);setPopupTarget(null);setVisibility('pill');}
      }
      popup.current={window:win,cleanup};
      win.addEventListener('pagehide',externalClose);
      timer=window.setInterval(()=>{if(win.closed)externalClose();},500);
      setVoice(false);setPopupTarget(win.document.body);win.focus();
    }catch{
      win.close();popup.current=null;setPopupTarget(null);
      setError('Could not open the separate command window. Continue in the in-app bar.');
    }
  }

  const panel=visibility==='hidden'?null:visibility==='pill'?
    <button type="button" className="ff-pill" onClick={open} aria-label="Expand FRIDAY Control computer command bar">
      <span className="ff-orb"><Spark/></span><span><strong>FRIDAY</strong><small>Control computer</small></span>
      <span className={'ff-dot '+(native?.enabled?'ready':'')}/><span aria-hidden="true">⌃</span>
    </button>:
    <section className="ff-float" aria-label="FRIDAY Freefall command bar"
      onKeyDown={e=>{if(e.key==='Escape'&&!busy){e.stopPropagation();void dismiss('pill');}}}>
      <div className="ff-head">
        <span className="ff-orb"><Spark/></span>
        <div className="ff-title"><strong>FRIDAY <span className="ff-title-light">/ FREEFALL</span></strong><small>Control computer · local preview</small></div>
        {!popupTarget&&<button type="button" className="ff-icon-button" aria-label="Pop out command bar" title="Open separate window (not always on top)" disabled={disabled} onClick={popOut}>↗</button>}
        <button type="button" className="ff-icon-button" aria-label="Minimize command bar" title="Minimize" disabled={!!busy} onClick={()=>void dismiss('pill')}>−</button>
        <button type="button" className="ff-icon-button" aria-label="Close command bar" title="Close" disabled={!!busy} onClick={()=>void dismiss('hidden')}>×</button>
      </div>
      <div className="ff-modes" aria-label="Choose command mode">
        <button type="button" className={tab==='command'?'selected':''} aria-pressed={tab==='command'} disabled={disabled} onClick={()=>{setTab('command');setError('');setNotice('');}}>Approved actions</button>
        <button type="button" className={tab==='simulation'?'selected':''} aria-pressed={tab==='simulation'} disabled={disabled} onClick={()=>{setTab('simulation');setVoice(false);setError('');setNotice('');}}>Freefall simulator</button>
        <button type="button" aria-pressed={tab==='teach'} className={tab==='teach'?'selected':''} disabled={disabled} onClick={()=>{setVoice(false);setTab('teach');}}>Teach</button>
      </div>
      <div className="ff-body">
        {statusError&&<div className="ff-message" role="status">{statusError}</div>}
        {tab==='teach'?<FreefallTeachPanel onDraft={text=>{change(text);setTab('command');setNotice('Guide loaded for review. Nothing has run.');}}/>:tab==='command'?<>
          <div className="ff-status-row"><span><i className={'ff-dot '+(native?.enabled?'ready':'')}/> {native?.enabled?'Windows commands ready':native?'Windows actions disabled':'Checking Windows actions'}</span><button type="button" className="ff-quiet" disabled={disabled} onClick={()=>void act('Refreshing status',refresh)}>Refresh</button></div>
          <div className="ff-composer">
            <label htmlFor="ff-command">What should FRIDAY do?</label>
            <textarea ref={input} id="ff-command" rows={2} maxLength={1500} value={command} disabled={disabled||!native?.enabled} placeholder="e.g. open Calculator" onChange={e=>change(e.target.value)}
              onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&lines.length===1&&!disabled&&native?.enabled){e.preventDefault();void review(lines[0]);}}}/>
            <div className="ff-composer-actions">
              <button type="button" className="ff-voice-toggle" disabled={disabled||!native?.enabled} aria-pressed={voice} onClick={()=>setVoice(!voice)}>
                <svg viewBox="0 0 20 20" width="16" height="16" fill="none" aria-hidden="true"><rect x="7" y="2" width="6" height="10" rx="3" stroke="currentColor" strokeWidth="1.5"/><path d="M5 9v1a5 5 0 0010 0V9M10 15v3m-3 0h6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/></svg> Dictate
              </button>
              <button type="button" className="ff-primary" disabled={disabled||lines.length!==1||!native?.enabled} onClick={()=>void review(lines[0])}>Review <span aria-hidden="true">↗</span></button>
            </div>
          </div>
          {voice&&<VoiceInputChoice disabled={disabled||!native?.enabled} conversationId="freefall-float" onDraft={draft}><p className="ff-caption">Local Whisper is not ready or selected. Continue typing; no cloud recording is available here.</p></VoiceInputChoice>}
          <div className="ff-chips" aria-label="Example commands">
            {['open Calculator','open Notepad','open Google','open YouTube','open VS Code'].map(item=><button type="button" key={item} disabled={disabled||!native?.enabled} onClick={()=>change(item)}>{item}</button>)}
          </div>
          <div className="ff-subrow">
            <span>Enter: review · Shift+Enter: new line</span>
            <button type="button" className="ff-quiet" disabled={disabled||!native?.enabled||!lines.length||lines.length>5} onClick={()=>void buildGuide()}>Guide only</button>
          </div>
          {!native?.enabled&&<p className="ff-caption">Start the local Windows preview with native desktop actions enabled. No actions can run until the status is ready.</p>}
          {!!guide.length&&<div className="ff-detail">
            <p className="ff-kicker">GUIDE · NOTHING EXECUTED</p>
            <ol>{guide.map((item,index)=><li key={index}>{describe(item.step)} {item.step.text&&<pre>{item.step.text}</pre>}<button type="button" className="ff-quiet" disabled={disabled} onClick={()=>void review(item.command)}>Review step</button></li>)}</ol>
          </div>}
          {preview&&<div className="ff-detail ff-review" aria-label="Review explicit desktop action">
            <p className="ff-kicker">APPROVAL REQUIRED <span>{remaining>0?remaining+'s':'Expired'}</span></p>
            <strong>{describe(preview)}</strong>
            {native?.execution_pointer&&<p className="ff-caption">A separate FRIDAY execution pointer will appear while this approved command runs. It does not move your mouse.</p>}
            {preview.text&&<pre>{preview.text}</pre>}
            {preview.action==='scratch_note'&&<p className="ff-caption">New private scratch file only; existing documents are untouched.</p>}
            {preview.action==='code_file'&&<p className="ff-caption">Syntax checked, saved as a new file; code will not execute.</p>}
            <div className="ff-approval"><button type="button" disabled={!!busy} onClick={()=>void cancel()}>Cancel</button><button type="button" className="ff-primary" disabled={!!busy||remaining<=0} onClick={()=>void confirm()}>Confirm &amp; run</button></div>
          </div>}
          {result&&<div role="status" className="ff-detail"><p className="ff-kicker">DISPATCH RESULT</p>
            <strong>{result.launch_requested?'Launch requested':'No app launch confirmed'}</strong>
            <p className="ff-caption">Local dispatch {result.elapsed_ms} ms. Check the visible Windows result.</p>
            {result.execution_pointer_shown&&<p className="ff-caption">{result.target_window_verified?'Execution pointer reached a verified app window.': 'Execution pointer indicated the launch; no verified app geometry.'} No mouse input injected.</p>}
            {result.url&&<p>{result.url}</p>}
            {result.scratch_path&&<p>New file: <code>{result.scratch_path}</code> ({result.characters_saved} characters). {result.code_executed===false?'Code not executed.':''}</p>}
          </div>}
        </>:<>
          <div className="ff-status-row"><span><i className={'ff-dot '+(ready?'ready':'')}/> {ready?'MCP runtime ready':engine?'MCP runtime unavailable':'Checking local runtime'}</span><button type="button" className="ff-quiet" disabled={!!busy} onClick={()=>void act('Refreshing status',refresh)}>Refresh</button></div>
          <div className="ff-sim-intro"><span className="ff-sim-icon" aria-hidden="true"><Spark/></span><div><strong>Freefall engine</strong><p>Real upstream MCP, synthetic desktop only</p></div></div>
          <div className="ff-checks"><span>Runtime <b>{engine?.runtime_installed?'Installed':'Not ready'}</b></span><span>Source <b>{engine?.source_available?'Available':'Unavailable'}</b></span><span>Mode <b>Dry run</b></span></div>
          <div className="ff-sim-actions"><button type="button" disabled={!ready||!!busy} onClick={()=>void simulate('check')}>Check MCP</button><button type="button" className="ff-primary" disabled={!ready||!!busy} onClick={()=>void simulate('demo')}>Run offline demo</button></div>
          <p className="ff-caption">The demo uses a fixed scripted task, not your command text. No actual screen capture, OS input, live planner or paid provider.</p>
          {!engine?.enabled&&<p className="ff-caption">Start the local preview with the Freefall engine enabled.</p>}
          {simulation&&<div className="ff-detail" role="status"><p className="ff-kicker">MCP RESPONSE</p>
            <strong>{simulation.engine} · {simulation.tools.length} available tools</strong>
            <p>{simulation.completed?'Offline demo completed; no real input executed.':'MCP tool discovery completed.'}</p>
            {simulation.planned_lines&&<pre>{simulation.planned_lines.join('\n')}</pre>}
            <details><summary>Tool definitions</summary><ul>{simulation.tools.map(tool=><li key={tool}>{tool}</li>)}</ul></details>
          </div>}
        </>}
        {busy&&<p className="ff-running" role="status"><span className="ff-spinner"/> {busy}…</p>}
        {notice&&<p role="status" className="ff-message">{notice}</p>}
        {error&&<p role="alert" className="ff-message ff-error">{error}</p>}
      </div>
      <div className="ff-foot"><i className="ff-lock" aria-hidden="true">⛨</i> Owner only · review before action · never enter secrets <span>{popupTarget?'Separate window':'In-app overlay'}</span></div>
    </section>;

  return <>
    <h2>FRIDAY Freefall command bar</h2>
    <p className="muted">A compact floating command interface for this Desktop page. Review and confirm each allowlisted Windows action, or inspect the real Freefall MCP offline simulator. Use the ↗ button for a separate compact window. Neither view is OS always-on-top.</p>
    <div className="ff-card-actions">
      <button ref={openButton} type="button" className="primary" onClick={open}><span aria-hidden="true">✧</span> Open command bar</button>
      <span className="small muted"><i className={'ff-dot '+(native?.enabled?'ready':'')}/> {native?.enabled?'Approved actions ready':'Local actions not ready'} · {ready?'MCP simulator ready':'Simulator not ready'}</span>
    </div>
    {panel&&createPortal(panel,popupTarget??document.body)}
  </>;
}
