import {useEffect,useState} from 'react'
import {CalendarClock,CheckCircle2,Save,Trash2,Pause,Play,Building2,Plus,RefreshCw,AlertCircle} from 'lucide-react'
import {createAgentSchedule,deleteAgentSchedule,getAgentSchedules,getBusinessProfile,getDailyAgentReport,saveBusinessProfile,setAgentScheduleEnabled,type AgentSchedule,type BusinessProfile,type AgentTask} from '../services/api'

type ProfileForm=Omit<BusinessProfile,'updated_at'>
const emptyProfile:ProfileForm={business_name:'',description:'',products_services:'',target_audience:'',brand_voice:'',goals:'',channels:'',working_preferences:''}
export default function BusinessAutomationPanel(){
 const [profile,setProfile]=useState<ProfileForm>(emptyProfile)
 const [schedules,setSchedules]=useState<AgentSchedule[]>([])
 const [prompt,setPrompt]=useState('')
 const [runAt,setRunAt]=useState('')
 const [cadence,setCadence]=useState('once')
 const [provider,setProvider]=useState('auto')
 const [model,setModel]=useState('')
 const [busy,setBusy]=useState(false)
 const [notice,setNotice]=useState('')
 const [error,setError]=useState('')
 const [reportDate,setReportDate]=useState(new Date().toLocaleDateString('en-CA',{timeZone:'Africa/Lagos'}))
 const [report,setReport]=useState<{date:string,total:number,counts:Record<string,number>,tasks:AgentTask[]}|null>(null)
 const refresh=async()=>{try{const [p,s,d]=await Promise.all([getBusinessProfile(),getAgentSchedules(),getDailyAgentReport(reportDate)]);const {updated_at,...form}=p.profile;setProfile(form);setSchedules(s.schedules);setReport(d);setError('')}catch(e){setError(e instanceof Error?e.message:'Could not load business settings.')}}
 useEffect(()=>{refresh()},[reportDate])
 const update=(key:keyof ProfileForm,value:string)=>setProfile(current=>({...current,[key]:value}))
 const save=async()=>{setBusy(true);setError('');setNotice('');try{const result=await saveBusinessProfile(profile);const {updated_at,...form}=result.profile;setProfile(form);setNotice('Business profile saved. New AI tasks will use this context.')}catch(e){setError(e instanceof Error?e.message:'Could not save business profile.')}finally{setBusy(false)}}
 const schedule=async()=>{if(!prompt.trim()||!runAt)return;setBusy(true);setError('');setNotice('');try{await createAgentSchedule({prompt:prompt.trim(),provider,model:model.trim()||null,cadence,run_at:runAt,timezone:'Africa/Lagos'});setPrompt('');setRunAt('');await refresh();setNotice('Scheduled workflow created in Africa/Lagos time.')}catch(e){setError(e instanceof Error?e.message:'Could not create schedule.')}finally{setBusy(false)}}
 const toggle=async(item:AgentSchedule)=>{try{await setAgentScheduleEnabled(item.id,!item.enabled);await refresh()}catch(e){setError(e instanceof Error?e.message:'Could not update schedule.')}}
 const remove=async(item:AgentSchedule)=>{try{await deleteAgentSchedule(item.id);await refresh();setNotice('Scheduled workflow deleted.')}catch(e){setError(e instanceof Error?e.message:'Could not delete schedule.')}}
 return <div className="business-automation-grid">
  <section className="panel business-profile-panel">
   <div className="card-title"><Building2 size={16}/> BUSINESS PROFILE <small>Private local context</small></div>
   <p className="business-panel-help">Tell Nexus how your business works. The profile is stored locally; relevant fields are sent to your selected AI provider with chats and tasks.</p>
   <div className="business-fields">
    <label>BUSINESS NAME<input value={profile.business_name} onChange={e=>update('business_name',e.target.value)} placeholder="Your business name"/></label>
    <label>WHAT THE BUSINESS DOES<textarea rows={3} value={profile.description} onChange={e=>update('description',e.target.value)} placeholder="Describe your business and what makes it valuable."/></label>
    <label>PRODUCTS AND SERVICES<textarea rows={3} value={profile.products_services} onChange={e=>update('products_services',e.target.value)} placeholder="List your products, services and key details."/></label>
    <label>TARGET CUSTOMERS<textarea rows={2} value={profile.target_audience} onChange={e=>update('target_audience',e.target.value)} placeholder="Who do you serve?"/></label>
    <label>BRAND VOICE<textarea rows={2} value={profile.brand_voice} onChange={e=>update('brand_voice',e.target.value)} placeholder="How should Nexus communicate on behalf of the business?"/></label>
    <label>BUSINESS GOALS<textarea rows={2} value={profile.goals} onChange={e=>update('goals',e.target.value)} placeholder="What outcomes matter most?"/></label>
    <label>CHANNELS AND PLATFORMS<textarea rows={2} value={profile.channels} onChange={e=>update('channels',e.target.value)} placeholder="Website, email, social platforms, storefronts…"/></label>
    <label>WORKING PREFERENCES<textarea rows={2} value={profile.working_preferences} onChange={e=>update('working_preferences',e.target.value)} placeholder="Boundaries, preferred processes and approval rules."/></label>
   </div>
   <button className="primary-action" onClick={save} disabled={busy}><Save size={14}/> Save business profile</button>
  </section>
  <section className="panel schedule-panel">
   <div className="card-title"><CalendarClock size={16}/> SCHEDULED WORKFLOWS <small>Africa/Lagos</small></div>
   <p className="business-panel-help">Schedule one-time, daily or weekly tasks. Nexus must be running for scheduled tasks to start.</p>
   <label className="schedule-prompt">TASK INSTRUCTION<textarea rows={3} value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="What should Nexus do at the scheduled time?"/></label>
   <div className="schedule-form-grid">
    <label>DATE AND TIME<input type="datetime-local" value={runAt} onChange={e=>setRunAt(e.target.value)}/></label>
    <label>REPEAT<select value={cadence} onChange={e=>setCadence(e.target.value)}><option value="once">Once</option><option value="daily">Every day</option><option value="weekly">Every week</option></select></label>
    <label>AI PROVIDER<select value={provider} onChange={e=>setProvider(e.target.value)}><option value="auto">Auto select</option><option value="gemini">Gemini</option><option value="openrouter">OpenRouter</option><option value="ollama">Ollama</option><option value="custom">Custom provider</option></select></label>
    <label>MODEL ID<input value={model} onChange={e=>setModel(e.target.value)} placeholder="Provider default"/></label>
   </div>
   <button className="primary-action" onClick={schedule} disabled={busy||!prompt.trim()||!runAt}><Plus size={14}/> Create schedule</button>
   <div className="schedule-list-head"><b>Your schedules</b><button onClick={refresh}><RefreshCw size={12}/> Refresh</button></div>
   {schedules.length===0?<div className="empty schedule-empty"><CalendarClock size={22}/><b>No scheduled workflows</b><p>Create a schedule to let Nexus start routine tasks automatically.</p></div>:<div className="schedule-list">{schedules.map(item=><div className="schedule-item" key={item.id}><div><b>{item.prompt}</b><small>{new Date(item.next_run_at).toLocaleString()} · {item.cadence} · {item.timezone}</small><span className={item.enabled?'schedule-enabled':'schedule-disabled'}>{item.enabled?'Enabled':'Paused'}</span></div><button title={item.enabled?'Pause schedule':'Enable schedule'} onClick={()=>toggle(item)}>{item.enabled?<Pause size={13}/>:<Play size={13}/>}</button><button title="Delete schedule" onClick={()=>remove(item)}><Trash2 size={13}/></button></div>)}</div>}
  </section>

  <section className="panel daily-report-panel">
   <div className="card-title"><CalendarClock size={16}/> DAILY ACTIVITY REPORT <small>Africa/Lagos</small></div>
   <div className="daily-report-toolbar"><label>REPORT DATE<input type="date" value={reportDate} onChange={e=>setReportDate(e.target.value)}/></label><button onClick={refresh}><RefreshCw size={12}/> Refresh report</button></div>
   {report&&<><div className="daily-report-stats"><span><b>{report.total}</b><small>Total tasks</small></span><span><b>{report.counts.completed||0}</b><small>Completed</small></span><span><b>{report.counts.failed||0}</b><small>Failed</small></span><span><b>{report.counts.paused||0}</b><small>Paused</small></span><span><b>{report.counts.waiting_approval||0}</b><small>Needs approval</small></span></div>
   {report.tasks.length===0?<p className="business-panel-help">No AI employee tasks were recorded on this date.</p>:<div className="daily-report-list">{report.tasks.map(task=><div key={task.id}><b>{task.prompt}</b><span>{task.status.replaceAll('_',' ')}</span></div>)}</div>}</>}
  </section>
  {(notice||error)&&<div className={error?'chat-error':'agent-notice'}>{error?<AlertCircle size={14}/>:<CheckCircle2 size={14}/>}{error||notice}</div>}
 </div>
}
