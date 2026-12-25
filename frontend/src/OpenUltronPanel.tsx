import {useEffect, useState} from 'react';
import {VoiceInputChoice} from './LocalVoice';

async function request(path:string, body?:unknown){
  const response=await fetch('/api/openultron/'+path,{
    credentials:'include',method:body===undefined?'GET':'POST',
    headers:{'Content-Type':'application/json','X-Friday-Request':'1'},
    body:body===undefined?undefined:JSON.stringify(body),
  });
  if(!response.ok){
    const data=await response.json().catch(()=>({detail:'Local request failed.'}));
    throw new Error(typeof data.detail==='string'?data.detail:'Local request failed.');
  }
  return response;
}
type Preview={token?:string; steps?:unknown; expires_in?:number; [key:string]:unknown};
export function OpenUltronPanel(){
  const [voice,setVoice]=useState<Record<string,unknown>|null>(null);
  const [pilot,setPilot]=useState<Record<string,unknown>|null>(null);
  const [text,setText]=useState('Hello. FRIDAY is ready.');
  const [commands,setCommands]=useState('open Calculator');
  const [preview,setPreview]=useState<Preview|null>(null);
  const [result,setResult]=useState<unknown>(null);
  const [audio,setAudio]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const refresh=async()=>{
    try{
      const [v,p]=await Promise.all([request('voice/status'),request('pilot/status')]);
      setVoice(await v.json());setPilot(await p.json());
    }catch(e){setError((e as Error).message);}
  };
  useEffect(()=>{void refresh();},[]);
  useEffect(()=>()=>{if(audio)URL.revokeObjectURL(audio);},[audio]);
  async function act(fn:()=>Promise<void>){
    setError('');setBusy(true);
    try{await fn();}catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  }
  return <section className="settings-card">
    <h3>OpenUltron · Voice & Pilot</h3>
    <p className="muted">Private Windows previews using pinned upstream OpenUltron source. No background microphone, remote screen capture, unrestricted control or cloud requests.</p>
    <button disabled={busy} onClick={()=>void act(refresh)}>Refresh status</button>
    {error&&<p role="alert" className="notice error">{error}</p>}
    <h4>Local voice output</h4>
    <p>{voice?.enabled===true&&voice?.available===true?'Voice enabled.':'Launch the OpenUltron Windows preview to enable voice.'} Windows installed voices; playback is local.</p>
    <label>Text to speak<textarea rows={3} maxLength={280} value={text} onChange={e=>setText(e.target.value)} disabled={busy}/></label>
    <button disabled={busy||!text.trim()||(voice?.enabled!==true||voice?.available!==true)} onClick={()=>void act(async()=>{
      setAudio('');
      const r=await request('voice/speak',{text});
      const blob=await r.blob();
      if(blob.type!=='audio/wav' || blob.size>10000000)throw new Error('Invalid local audio.');
      setAudio(URL.createObjectURL(blob));
    })}>Generate local speech</button>
    {audio&&<p><audio controls src={audio}/></p>}
    <h4>Pilot · review before running</h4>
    <p>{pilot?.enabled===true&&pilot?.available===true?'Pilot enabled.':'Launch the OpenUltron Windows preview to enable Pilot.'} Use only allowlisted app commands. No arbitrary keyboard input or shell.</p>
    <label>Commands<textarea rows={3} maxLength={1500} value={commands} onChange={e=>{setCommands(e.target.value);setResult(null);}} disabled={busy||!!preview} placeholder={'open Calculator'}/></label>
        <VoiceInputChoice disabled={busy||!!preview} conversationId="openultron-pilot" onDraft={draft=>{
      const cleaned=draft.trim();
      const launch=/^open (calculator|notepad|vs code)[.!?]?$/i.exec(cleaned);
      setCommands(launch?'open '+launch[1]:cleaned.slice(0,1500));setResult(null);
    }}><p className="small muted">Offline dictation requires local Whisper setup. Typed Pilot commands remain available.</p></VoiceInputChoice>
    <div className="prompt-chips"><button disabled={busy||!!preview} onClick={()=>setCommands('open Calculator')}>Calculator</button><button disabled={busy||!!preview} onClick={()=>setCommands('open Notepad')}>Notepad</button><button disabled={busy||!!preview} onClick={()=>setCommands('open VS Code')}>VS Code</button></div>
    <button disabled={busy||!!preview||!commands.trim()||(pilot?.enabled!==true||pilot?.available!==true)} onClick={()=>void act(async()=>{
      setResult(null);const r=await request('pilot/preview',{commands});const p=await r.json();
      if(typeof p.token!=='string')throw new Error('No confirmation token returned.');
      setPreview(p);
    })}>Preview Pilot plan</button>
    {preview&&<div>
      <p><strong>Review every action before confirming.</strong></p>
      <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(preview.steps??{},null,2)}</pre>
      <button className="primary" disabled={busy} onClick={()=>void act(async()=>{
        const token=preview.token;setPreview(null);
        setResult(await (await request('pilot/confirm',{token})).json());
      })}>Confirm and run approved plan</button>{' '}
      <button disabled={busy} onClick={()=>void act(async()=>{
        const token=preview.token;setPreview(null);
        await request('pilot/cancel',{token});
      })}>Cancel</button>
    </div>}
    {result!==null&&<pre role="status" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(result,null,2)}</pre>}
    <p className="small muted">Full upstream desktop runtime, live AI planning and always-listening voice are not enabled. <a href="https://github.com/codeWithNitish01/OpenUltron" target="_blank" rel="noreferrer noopener">OpenUltron (Apache-2.0)</a></p>
  </section>;
}
