import {useEffect,useRef,useState} from 'react';
import './freefall-teach.css';
type Step={kind:string;app:string;command:string|null;note:string};
type Session={session_id:string;phase:string;remaining_seconds:number;steps:Step[];visible_marker:boolean;reason:string};
type Guide={guide_id:string;steps:Step[]};
async function req<T>(path:string, body?:object, keepalive=false):Promise<T>{
 const r=await fetch('/api/desktop/teach/'+path,{method:body?'POST':'GET',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Friday-Request':'1'},body:body?JSON.stringify(body):undefined,keepalive});
 const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Teach service unavailable.');return d;
}
function discard(id:string){void req('cancel',{session_id:id},true).catch(()=>{});}
export function FreefallTeachPanel({onDraft}:{onDraft:(s:string)=>void}){
 const [ready,setReady]=useState(false),[s,setS]=useState<Session|null>(null),[guides,setGuides]=useState<Guide[]>([]),[sec,setSec]=useState(60),[example,setExample]=useState(''),[msg,setMsg]=useState(''),[busy,setBusy]=useState(false);
 const generation=useRef(0),active=useRef(''),lock=useRef(false);
 useEffect(()=>{const gen=++generation.current;function close(){++generation.current;if(active.current)discard(active.current);active.current='';}
 window.addEventListener('pagehide',close);
 void (async()=>{try{const st=await req<{available:boolean}>('status');const saved=await req<{guides:Guide[]}>('saved');if(generation.current===gen){setReady(st.available);setGuides(saved.guides);if(!st.available)setMsg('Windows marker unavailable.');}}catch(e){if(generation.current===gen)setMsg(String(e));}})();
 return()=>{window.removeEventListener('pagehide',close);close();};},[]);
 const id=s?.session_id,phase=s?.phase;
 useEffect(()=>{if(!id||!['starting','recording','stopping'].includes(phase||''))return;
 let dead=false,polling=false;const t=window.setInterval(async()=>{if(polling||lock.current)return;polling=true;
 try{const n=await req<Session>('state/'+encodeURIComponent(id));if(!dead&&!lock.current&&active.current===id)setS(n);}
 catch{if(!dead){discard(id);active.current='';setS(null);setMsg('Lost contact. Discard requested; the recorder also has a fixed time limit.');}}finally{polling=false;}},750);return()=>{dead=true;clearInterval(t);};},[id,phase]);
 async function action(name:string){if(lock.current)return;lock.current=true;setBusy(true);setMsg('');const gen=generation.current;
 try{const n=await req<Session>(name,name==='start'?{seconds:sec}:{session_id:id,...(name==='example'?{command:example}:{})});
 if(gen!==generation.current){if(name==='start')discard(n.session_id);return;}active.current=['cancelled','saved','failed'].includes(n.phase)?'':n.session_id;setS(n);if(name==='example')setExample('');
 if(name==='save'){const g=await req<{guides:Guide[]}>('saved');if(gen===generation.current)setGuides(g.guides);}
 }catch(e){if(gen===generation.current)setMsg(String(e));}finally{lock.current=false;if(gen===generation.current)setBusy(false);}}
 const pending=!!s&&!['cancelled','saved','failed'].includes(s.phase);
 return <div className="ff-teach"><strong>Teach FRIDAY a workflow</strong><p>Records only supported app switches while the visible marker is on. No screenshots, keys, URLs or editor contents. Nothing runs automatically.</p>
 {!pending&&<><label>Session duration <select value={sec} onChange={e=>setSec(Number(e.target.value))}>{[10,30,60,90,120].map(t=><option key={t} value={t}>{t} seconds</option>)}</select></label><button disabled={!ready||busy} onClick={()=>void action('start')}>Start visible session</button></>}
 {s&&<p role="status">{s.phase}{s.visible_marker?' · marker visible':''}{s.phase==='recording'?' · '+s.remaining_seconds+'s remaining':''}{s.reason?' · '+s.reason:''}</p>}
 {pending&&s&&<>{['starting','recording'].includes(s.phase)&&<button disabled={busy} onClick={()=>void action('stop')}>Stop and review</button>}
 {s.phase==='review'&&<><ol>{s.steps.map((st,i)=><li key={i}>{st.app}: {st.command||st.note}</li>)}</ol><label>Optional scratch example<input value={example} maxLength={300} placeholder="create Python hello world" onChange={e=>setExample(e.target.value)}/></label><button disabled={busy||!example.trim()} onClick={()=>void action('example')}>Add example</button><button disabled={busy||!s.steps.length} onClick={()=>void action('save')}>Approve and save guide</button></>}
 <button disabled={busy} onClick={()=>void action('cancel')}>Discard session</button></>}
 {msg&&<p role="alert">{msg}</p>}
 {!pending&&guides.map(g=>{const lines=g.steps.flatMap(st=>st.command?[st.command]:[]).slice(0,5);return <button key={g.guide_id} disabled={busy||!lines.length} onClick={()=>onDraft(lines.join('\n'))}>Review draft: {lines.join(' → ')||'No supported commands'}</button>;})}</div>;
}