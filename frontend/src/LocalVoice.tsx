import {useEffect, useRef, useState, type ReactNode} from 'react';
import {convertToWav} from './localVoiceWav';
import './voice.css';

type Language='auto'|'en'|'te';
type Take={cancelled:boolean;stream?:MediaStream;recorder?:MediaRecorder;timer?:number;controller?:AbortController};
function release(t:Take) {if(t.timer!==undefined)window.clearTimeout(t.timer);t.stream?.getTracks().forEach(x=>x.stop());}
function LocalVoice({onDraft,disabled,onRecordingStateChange}:{onDraft:(text:string)=>void;disabled:boolean;onRecordingStateChange?:(active:boolean)=>void}) {
  const [phase,setPhase]=useState<'idle'|'opening'|'recording'|'transcribing'>('idle');
  const [language,setLanguage]=useState<Language>('auto');
  const [text,setText]=useState('');const [error,setError]=useState('');
  const active=useRef<Take|null>(null);
  const recordingCallback = useRef(onRecordingStateChange);
  recordingCallback.current = onRecordingStateChange;
  useEffect(()=>{recordingCallback.current?.(phase!=='idle');},[phase]);
  function abandon(){const t=active.current;if(!t)return;t.cancelled=true;t.controller?.abort();if(t.recorder?.state==='recording')t.recorder.stop();release(t);active.current=null;}
  function cancel(){abandon();setPhase('idle');}
  useEffect(()=>()=>{abandon();recordingCallback.current?.(false);},[]);
  useEffect(()=>{if(disabled)cancel();},[disabled]);
  const start=async()=>{
    if(disabled||active.current)return;
    if(!navigator.mediaDevices?.getUserMedia||typeof MediaRecorder==='undefined'){setError('Local recording unavailable in this browser.');return;}
    setError('');setText('');recordingCallback.current?.(true);setPhase('opening');
    const t:Take={cancelled:false};active.current=t;
    try{
      t.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
      if(t.cancelled||active.current!==t){release(t);return;}
      const recorder=new MediaRecorder(t.stream);t.recorder=recorder;
      const chunks:Blob[]=[];let size=0;
      recorder.ondataavailable=e=>{if(t.cancelled||active.current!==t)return;size+=e.data.size;if(size>4*1024*1024){cancel();setError('Recording exceeded size limit.');return;}if(e.data.size)chunks.push(e.data);};
      recorder.onerror=()=>{if(active.current!==t||t.cancelled)return;cancel();setError('Microphone recording failed.');};
      recorder.onstop=async()=>{
        release(t);if(t.cancelled||active.current!==t)return;setPhase('transcribing');
        try{
          const wav=await convertToWav(new Blob(chunks,{type:recorder.mimeType}));
          if(t.cancelled||active.current!==t)return;
          t.controller=new AbortController();
          const r=await fetch('/api/voice/local/transcribe?language='+language,{method:'POST',credentials:'include',headers:{'Content-Type':'audio/wav','X-Friday-Request':'1'},body:wav,signal:t.controller.signal});
          const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'Local dictation failed.');
          if(!t.cancelled&&active.current===t){setText(data.text||'');if(!data.text)setError('No speech recognized.');}
        }catch(e){if(!t.cancelled&&active.current===t)setError((e as Error).message);}
        finally{if(active.current===t){active.current=null;setPhase('idle');}}
      };
      recorder.start(250);setPhase('recording');t.timer=window.setTimeout(()=>{if(recorder.state==='recording')recorder.stop();},15000);
    }catch(e){release(t);if(active.current===t){active.current=null;setPhase('idle');setError((e as Error).message);}}
  };
  return <section className="friday-voice" aria-label="Local dictation"><div className="friday-voice-actions">
    <label>Language <select value={language} disabled={phase!=='idle'} onChange={e=>setLanguage(e.target.value as Language)}><option value="auto">Auto-detect</option><option value="en">English</option><option value="te">Telugu</option></select></label>
    {phase==='recording'?<button type="button" className="voice-button active" onClick={()=>active.current?.recorder?.stop()}>■ Stop and transcribe</button>:<button type="button" className="voice-button" onClick={()=>void start()} disabled={disabled||phase!=='idle'}>◉ Record locally</button>}
    {phase!=='idle'&&<button type="button" className="voice-button" onClick={cancel}>Cancel</button>}</div>
    <p className="voice-status" role="status">{error||(phase==='opening'?'Opening microphone…':phase==='recording'?'Recording, max 15 seconds.':phase==='transcribing'?'Transcribing on this PC…':'Local dictation ready.')}</p>
    {text&&<><label>Review transcript<textarea value={text} maxLength={8000} onChange={e=>setText(e.target.value)}/></label><button type="button" className="voice-button" disabled={disabled||!text.trim()} onClick={()=>{onDraft(text);setText('');}}>Use transcript</button></>}
    <details className="voice-privacy"><summary>Dictation privacy</summary>Audio is processed on your local Windows PC. Review the text before adding it to your draft. A cloud model receives text only if you subsequently send it using that mode.</details></section>;
}
export function VoiceInputChoice({children,onDraft,disabled=false,conversationId,owner=true,onRecordingStateChange}:{children:ReactNode;onDraft:(text:string)=>void;disabled?:boolean;conversationId?:string|null;owner?:boolean;onRecordingStateChange?:(active:boolean)=>void}){
  const [available,setAvailable]=useState(false);const [local,setLocal]=useState(false);
  useEffect(()=>{let current=true;if(owner)fetch('/api/voice/local/status',{credentials:'include'}).then(r=>r.ok?r.json():null).then(d=>{if(current&&d?.configured){setAvailable(true);setLocal(true);}}).catch(()=>{});return()=>{current=false;};},[owner]);
  return <>{available&&owner&&<label className="voice-autoread"><input type="checkbox" checked={local} disabled={disabled} onChange={e=>setLocal(e.target.checked)}/> Offline dictation (Whisper)</label>}
    {available&&local&&owner?<LocalVoice key={conversationId??'new'} onDraft={onDraft} disabled={disabled} onRecordingStateChange={onRecordingStateChange}/>:children}</>;
}
