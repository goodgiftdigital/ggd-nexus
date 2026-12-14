import {useCallback,useEffect,useState} from 'react'
import {Eye,Hand,Pause,Play,RefreshCw,ShieldCheck,Square,Monitor,AlertCircle} from 'lucide-react'
import {getComputerSessionState,inspectComputerSession,pauseComputerSession,resumeComputerSession,startComputerSession,stopComputerSession,takeOverComputerSession,type ComputerInspection,type ComputerSessionState} from '../services/api'

export default function ComputerUseMonitor(){
 const [state,setState]=useState<ComputerSessionState|null>(null)
 const [inspection,setInspection]=useState<ComputerInspection|null>(null)
 const [busy,setBusy]=useState(false)
 const [error,setError]=useState('')
 const refresh=useCallback(async()=>{
  try{
   const current=await getComputerSessionState();setState(current)
   if(current.status!=='stopped'){
    const frame=await inspectComputerSession();setInspection(frame)
   }else{setInspection(null)}
  }catch(e){setError(e instanceof Error?e.message:'Computer use is not available.')}
 },[])
 useEffect(()=>{refresh();const timer=window.setInterval(refresh,2200);return()=>window.clearInterval(timer)},[refresh])
 const act=async(action:()=>Promise<ComputerSessionState>)=>{
  setBusy(true);setError('')
  try{const next=await action();setState(next);if(next.status!=='stopped'){const frame=await inspectComputerSession();setInspection(frame)}else{setInspection(null)}}
  catch(e){setError(e instanceof Error?e.message:'Could not change the computer-use session.')}
  finally{setBusy(false)}
 }
 const status=state?.status||'stopped'
 const pointer=inspection?.pointer||state?.pointer
 const screen=inspection?.screen
 return <section className="panel computer-monitor">
  <div className="computer-monitor-head"><div><div className="card-title"><Monitor size={16}/> WINDOWS COMPUTER USE <small className={'computer-state '+status}>{status.replace('_',' ')}</small></div><p>{state?.reason||'Start a local desktop session to let Nexus inspect and control visible Windows applications.'}</p></div><button className="agent-refresh" onClick={refresh} disabled={busy}><RefreshCw size={13}/> Refresh</button></div>
  <div className="computer-controls">
   {status==='stopped'?<button onClick={()=>act(startComputerSession)} disabled={busy}><Play size={13}/> Start session</button>:<>
    {status==='running'?<button onClick={()=>act(pauseComputerSession)} disabled={busy}><Pause size={13}/> Pause</button>:<button onClick={()=>act(resumeComputerSession)} disabled={busy}><Play size={13}/> Resume</button>}
    <button className="takeover" onClick={()=>act(takeOverComputerSession)} disabled={busy}><Hand size={13}/> Take over</button>
    <button className="stop" onClick={()=>act(stopComputerSession)} disabled={busy}><Square size={12}/> Stop</button>
   </>}
   <span><ShieldCheck size={13}/> Screen capture stays on this computer.</span>
  </div>
  {error&&<div className="chat-error"><AlertCircle size={14}/>{error}</div>}
  {screen?<div className="computer-screen-wrap"><div className="computer-screen-meta"><span><Eye size={12}/> {inspection?.active_window.title||'Active desktop'}</span><small>{screen.width} × {screen.height} · {inspection?.perception}</small></div><div className="computer-screen"><img src={'data:'+screen.mime_type+';base64,'+screen.image_base64} alt="Live Windows desktop preview"/>{pointer&&<span className="ai-pointer" style={{left:(pointer.x/screen.width*100)+'%',top:(pointer.y/screen.height*100)+'%'}}><i/><b>AI pointer</b></span>}</div></div>:<div className="computer-empty"><Monitor size={24}/><b>Desktop monitor is inactive</b><small>Start a session to display the real Windows screen and pointer position.</small></div>}
  {inspection&&<div className="computer-inspection"><b>Accessible controls detected</b><span>{inspection.elements.length} controls in the active window</span><div>{inspection.elements.slice(0,12).map((item,index)=><span key={index} title={item.control_type}>{item.name||item.control_type||'Unnamed control'}</span>)}</div></div>}
 </section>
}
