import {useEffect,useState} from 'react';
import './quick-tools.css';
type Readiness={math:boolean;clock:boolean;system_status:boolean;model_calls:boolean};
type Result={kind:string;text:string;model_calls:boolean};
export function QuickTools({owner}:{owner:boolean}){
 const [status,setStatus]=useState<Readiness|null>(null),[command,setCommand]=useState(''),[result,setResult]=useState<Result|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{if(!owner)return;let active=true;void fetch('/api/openultron/quick-tools/status',{credentials:'same-origin'}).then(r=>r.ok?r.json():null).then(s=>{if(active&&s)setStatus(s);}).catch(()=>{});return()=>{active=false;};},[owner]);
 async function run(text:string){if(busy||!text.trim())return;setBusy(true);setError('');setResult(null);setCommand(text);
  try{const r=await fetch('/api/openultron/quick-tools/run',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Friday-Request':'1'},body:JSON.stringify({command:text})});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Local tool unavailable.');setResult(d);}
  catch(e){setError(String(e));}finally{setBusy(false);}}
 if(!owner||!status)return null;
 return <details className="quick-tools"><summary>Local quick tools <span>Offline · no model</span></summary>
 <p>Results remain in this panel, not sent to the chat model or stored as memories.</p>
 <div className="quick-tools-buttons"><button type="button" disabled={busy||!status.math} onClick={()=>void run('calculate 12 + 30')}>Calculator</button><button type="button" disabled={busy||!status.clock} onClick={()=>void run('what time is it')}>Time</button><button type="button" disabled={busy||!status.clock} onClick={()=>void run('date today')}>Date</button><button type="button" disabled={busy||!status.system_status} onClick={()=>void run('system status')}>PC status</button></div>
 <form onSubmit={e=>{e.preventDefault();void run(command);}}><input aria-label="Local tool command" placeholder="calculate sqrt(144)" value={command} maxLength={180} onChange={e=>setCommand(e.target.value)}/><button disabled={busy||!command.trim()}>Run locally</button></form>
 {busy&&<p role="status">Running locally…</p>}{result&&<output aria-live="polite">{result.text}</output>}{error&&<p role="alert">{error}</p>}</details>;
}