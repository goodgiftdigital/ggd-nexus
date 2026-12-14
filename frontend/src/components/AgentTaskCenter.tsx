import {useCallback,useEffect,useMemo,useState} from 'react'
import {Activity,AlertCircle,CheckCircle2,Clock3,LoaderCircle,PauseCircle,Play,RefreshCw,ShieldCheck,Square,Terminal,Workflow} from 'lucide-react'
import ComputerUseMonitor from './ComputerUseMonitor'
import BusinessAutomationPanel from './BusinessAutomationPanel'
import {cancelAgentTask,createAgentTask,decideAgentApproval,getAgentTask,getAgentTaskEvents,getAgentTasks,pauseAgentTask,resumeAgentTask,type AgentApproval,type AgentTask,type AgentTaskEvent} from '../services/api'

const statusLabel:Record<string,string>={queued:'Queued',running:'Working',paused:'Paused',waiting_approval:'Needs approval',completed:'Completed',failed:'Failed',cancelled:'Cancelled',interrupted:'Interrupted'}
const formatDate=(value:string)=>{try{return new Date(value.replace(' ','T')+'Z').toLocaleString()}catch{return value}}
export default function AgentTaskCenter(){
 const [tasks,setTasks]=useState<AgentTask[]>([])
 const [selected,setSelected]=useState<string>('')
 const [events,setEvents]=useState<AgentTaskEvent[]>([])
 const [approvals,setApprovals]=useState<AgentApproval[]>([])
 const [prompt,setPrompt]=useState('')
 const [provider,setProvider]=useState('auto')
 const [model,setModel]=useState('')
 const [fromDate,setFromDate]=useState('')
 const [toDate,setToDate]=useState('')
 const [busy,setBusy]=useState(false)
 const [message,setMessage]=useState('')
 const [error,setError]=useState('')
 const refresh=useCallback(async()=>{
  try{
   const data=await getAgentTasks(100);setTasks(data.tasks)
   if(selected){
    const detail=await getAgentTask(selected);setApprovals(detail.approvals)
    const log=await getAgentTaskEvents(selected);setEvents(log.events)
   }
  }catch(e){setError(e instanceof Error?e.message:'Could not refresh task activity.')}
 },[selected])
 useEffect(()=>{refresh();const timer=window.setInterval(refresh,2500);return()=>window.clearInterval(timer)},[refresh])
 const choose=async(id:string)=>{setSelected(id);setError('');try{const [detail,log]=await Promise.all([getAgentTask(id),getAgentTaskEvents(id)]);setApprovals(detail.approvals);setEvents(log.events)}catch(e){setError(e instanceof Error?e.message:'Could not load task details.')}}
 const submit=async()=>{
  if(!prompt.trim()||busy)return
  setBusy(true);setError('');setMessage('')
  try{const data=await createAgentTask(prompt.trim(),provider,model.trim()||null);setPrompt('');setSelected(data.task.id);setMessage('Task submitted to the AI employee.');await refresh()}
  catch(e){setError(e instanceof Error?e.message:'Could not submit this task.')}
  finally{setBusy(false)}
 }
 const cancel=async()=>{if(!selected)return;try{await cancelAgentTask(selected);setMessage('Cancellation requested.');await refresh()}catch(e){setError(e instanceof Error?e.message:'Could not cancel task.')}}
 const pause=async()=>{if(!selected)return;try{await pauseAgentTask(selected);setMessage('Task paused safely between AI actions.');await refresh()}catch(e){setError(e instanceof Error?e.message:'Could not pause task.')}}
 const resume=async()=>{if(!selected)return;try{await resumeAgentTask(selected);setMessage('Task resumed.');await refresh()}catch(e){setError(e instanceof Error?e.message:'Could not resume task.')}}
 const decide=async(approval:AgentApproval,approved:boolean)=>{
  if(!selected)return
  try{await decideAgentApproval(selected,approval.id,approved);setMessage(approved?'Approval accepted. Nexus is resuming the task.':'Action rejected. The task has been stopped.');await refresh()}
  catch(e){setError(e instanceof Error?e.message:'Could not process approval.')}
 }
 const filtered=useMemo(()=>tasks.filter(task=>{const date=task.created_at?.slice(0,10)||'';return(!fromDate||date>=fromDate)&&(!toDate||date<=toDate)}),[tasks,fromDate,toDate])
 const summary={completed:filtered.filter(task=>task.status==='completed').length,active:filtered.filter(task=>['queued','running'].includes(task.status)).length,paused:filtered.filter(task=>task.status==='paused').length,approval:filtered.filter(task=>task.status==='waiting_approval').length,failed:filtered.filter(task=>task.status==='failed').length}
 const active=tasks.find(task=>task.id===selected)
 const canCancel=!!active&&['queued','running','waiting_approval','paused'].includes(active.status)
 const canPause=!!active&&active.status==='running'
 const canResume=!!active&&active.status==='paused'
 return <section className="agent-center">
  <div className="agent-intro"><div><small className="eyebrow orange">AUTONOMOUS WORKSPACE</small><h2>AI Employee</h2><p>Give Nexus a task. Track its work, review requested actions, and see the recorded outcome.</p></div><button className="agent-refresh" onClick={refresh}><RefreshCw size={14}/> Refresh</button></div>
  <div className="agent-command panel">
   <div className="card-title"><Workflow size={16}/> NEW TASK <small>Bounded tools · Human approval for writes</small></div>
   <textarea value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Tell Nexus what you want done. Example: Find the project brief in my workspace and summarize the key deliverables." rows={3}/>
   <div className="agent-form-foot"><div className="agent-selects"><label>AI PROVIDER<select value={provider} onChange={e=>setProvider(e.target.value)}><option value="auto">Auto select</option><option value="gemini">Gemini</option><option value="openrouter">OpenRouter</option><option value="ollama">Ollama Local</option><option value="custom">Custom provider</option></select></label><label>MODEL ID<input value={model} onChange={e=>setModel(e.target.value)} placeholder="Use provider default"/></label></div><button className="primary-action" disabled={!prompt.trim()||busy} onClick={submit}>{busy?<LoaderCircle size={15} className="agent-spin"/>:<Play size={15}/>} Start task</button></div>
  </div>
  {message&&<div className="agent-notice"><CheckCircle2 size={14}/>{message}</div>}
  {error&&<div className="chat-error"><AlertCircle size={14}/>{error}</div>}
  <div className="agent-grid">
   <section className="panel agent-task-list">
    <div className="agent-section-head"><div className="card-title"><Activity size={16}/> TASK HISTORY <small>{filtered.length} records</small></div><div className="agent-date-filter"><input aria-label="From date" type="date" value={fromDate} onChange={e=>setFromDate(e.target.value)}/><input aria-label="To date" type="date" value={toDate} onChange={e=>setToDate(e.target.value)}/></div></div>
    <div className="agent-summary"><span><b>{summary.completed}</b><small>Completed</small></span><span><b>{summary.active}</b><small>Active</small></span><span><b>{summary.paused}</b><small>Paused</small></span><span><b>{summary.approval}</b><small>Needs approval</small></span><span><b>{summary.failed}</b><small>Failed</small></span></div>
    {filtered.length===0?<div className="empty"><Workflow size={24}/><b>No tasks yet</b><p>Submit your first instruction above. Task history will appear here.</p></div>:<div className="agent-task-items">{filtered.map(task=><button key={task.id} onClick={()=>choose(task.id)} className={'agent-task-item '+(selected===task.id?'selected':'')}><span className={'task-state state-'+task.status}>{task.status==='running'?<LoaderCircle size={14}/>:task.status==='completed'?<CheckCircle2 size={14}/>:task.status==='waiting_approval'?<ShieldCheck size={14}/>:<Clock3 size={14}/>}</span><span className="task-item-copy"><b>{task.prompt}</b><small>{formatDate(task.created_at)} · {(task.provider||'auto').toUpperCase()}</small></span><span className={'task-status status-'+task.status}>{statusLabel[task.status]||task.status}</span></button>)}</div>}
   </section>
   <section className="panel agent-detail">
    <div className="card-title"><Terminal size={16}/> TASK DETAILS {active&&<small>{active.id.slice(0,8)}</small>}</div>
    {!active?<div className="empty"><Activity size={23}/><b>Select a task</b><p>Choose a task from history to inspect its progress and result.</p></div>:<>
     <div className="agent-detail-title"><span className={'task-status status-'+active.status}>{statusLabel[active.status]}</span><div>{active.prompt}</div><small>{formatDate(active.created_at)} · {active.provider}{active.model?' / '+active.model:''}</small></div>
     {approvals.map(approval=><div className="approval-request" key={approval.id}><div className="approval-title"><ShieldCheck size={17}/> Action requires your approval</div><b>{approval.tool_name}</b><pre>{JSON.stringify(JSON.parse(approval.arguments_json),null,2)}</pre><small>Expires: {formatDate(approval.expires_at)}</small><div className="approval-actions"><button onClick={()=>decide(approval,true)}>Approve exact action</button><button onClick={()=>decide(approval,false)}>Reject</button></div></div>)}
     {active.result&&<div className="agent-result"><b><CheckCircle2 size={14}/> Result</b><p>{active.result}</p></div>}
     {active.error&&<div className="agent-error"><b><AlertCircle size={14}/> Error</b><p>{active.error}</p></div>}
     <div className="agent-task-controls">{canPause&&<button className="agent-pause" onClick={pause}><PauseCircle size={13}/> Pause task</button>}{canResume&&<button className="agent-resume" onClick={resume}><Play size={13}/> Resume task</button>}{canCancel&&<button className="agent-cancel" onClick={cancel}><Square size={13}/> Stop task</button>}</div>
     <div className="agent-event-list"><b>Activity log</b>{events.length===0?<small>No activity recorded yet.</small>:events.map(event=><div className="agent-event" key={event.id}><i/><div><span>{event.event_type.replaceAll('.',' ')}</span><p>{event.message}</p><small>{formatDate(event.created_at)}</small></div></div>)}</div>
    </>}
   </section>
  </div>
  <BusinessAutomationPanel/>
  <ComputerUseMonitor/>
  <p className="agent-safety-note"><ShieldCheck size={13}/> Nexus uses allow-listed local workspace tools. File creation, edits, moves and desktop input require approval. Computer use is available only while you have explicitly started the Windows session.</p>
 </section>
}
