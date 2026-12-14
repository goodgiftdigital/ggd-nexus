import {invoke,isTauri} from '@tauri-apps/api/core'
const API='http://127.0.0.1:8008'

async function request<T>(path:string, options?:RequestInit):Promise<T>{
 const engineToken=isTauri()?await invoke<string>('get_engine_token'):''
 const method=(options?.method??'GET').toUpperCase()
 const maxAttempts=method==='GET'?40:1
 for(let attempt=0;attempt<maxAttempts;attempt++){
  let response:Response
  try{response=await fetch(API+path,{...options,headers:{'Content-Type':'application/json',...(engineToken?{'X-Nexus-Token':engineToken}:{}),...(options?.headers||{})}})}
  catch(error){if(method!=='GET'||attempt===maxAttempts-1)throw error;await new Promise(resolve=>setTimeout(resolve,500));continue}
  if(!response.ok){let message='Engine request failed ('+response.status+')';try{const data=await response.json();message=data.detail||message}catch{}throw new Error(message)}
  return response.json()
 }
 throw new Error('The Nexus engine did not become ready in time. Please restart the app and try again.')
}
export const getHealth=()=>request<{ok:boolean,version:string}>('/health')
export const getOllamaStatus=()=>request<{ollama_available:boolean,models:string[],configured_model:string}>('/api/system/ollama-status')
export type ChatMessage={role:'user'|'assistant',content:string,provider?:string,model?:string}
export type Conversation={id:string,title:string,provider:string,created_at:string,updated_at:string}
export const sendChat=(prompt:string,provider:string,conversationId:string|null,model?:string|null)=>request<{conversation_id:string,provider:string|null,model?:string|null,reply:string|null,error?:string}>('/api/chat',{method:'POST',body:JSON.stringify({prompt,provider,model:model||null,conversation_id:conversationId})})
export const getConversations=()=>request<{conversations:Conversation[]}>('/api/conversations')
export const getConversation=(id:string)=>request<{conversation:Conversation,messages:ChatMessage[]}>('/api/conversations/'+encodeURIComponent(id))
export type NexusConfig={gemini_configured:boolean,gemini_model:string,ollama:{ollama_available:boolean,models:string[],configured_model:string}}
export const getConfig=()=>request<NexusConfig>('/api/config')
export const saveGeminiKey=(api_key:string)=>request<{ok:boolean,gemini_configured:boolean,message:string}>('/api/config/gemini',{method:'POST',body:JSON.stringify({api_key})})
export const removeGeminiKey=()=>request<{ok:boolean,gemini_configured:boolean}>('/api/config/gemini',{method:'DELETE'})
export type ProviderType='gemini'|'openai'|'ollama'
export type Provider={id:string,type:ProviderType,name:string,enabled:boolean,base_url:string|null,model:string|null,configured:boolean,credential_configured:boolean}
export const getProviders=()=>request<{providers:Provider[]}>('/api/providers')
export const saveProvider=(id:string,data:{type:ProviderType,name:string,base_url:string|null,model:string|null,enabled:boolean})=>request<{provider:Provider}>('/api/providers/'+encodeURIComponent(id),{method:'PUT',body:JSON.stringify(data)})
export const saveProviderCredential=(id:string,api_key:string)=>request<{ok:boolean,credential_configured:boolean}>('/api/providers/'+encodeURIComponent(id)+'/credential',{method:'PUT',body:JSON.stringify({api_key})})
export const testProvider=(id:string)=>request<{ok:boolean,provider:string,model:string|null,message:string}>('/api/providers/'+encodeURIComponent(id)+'/test',{method:'POST'})
export const getProviderModels=(id:string)=>request<{models:{id:string,name:string,size?:number|null}[]}>('/api/providers/'+encodeURIComponent(id)+'/models')
export const deleteProvider=(id:string)=>request<{ok:boolean}>('/api/providers/'+encodeURIComponent(id),{method:'DELETE'})

export type OllamaModel={name:string,size:number|null,digest:string|null,modified_at:string|null}
export type ModelOperation={id:string,kind:string,model:string,status:string,completed:number,total:number|null,message:string}
export const getOllamaModels=()=>request<{models:OllamaModel[]}>('/api/models/ollama')
export const startOllamaPull=(model_name:string)=>request<{operation_id:string}>('/api/models/ollama/pull',{method:'POST',body:JSON.stringify({model_name})})
export const deleteOllamaModel=(name:string)=>request<{ok:boolean}>('/api/models/ollama/'+encodeURIComponent(name),{method:'DELETE'})
export const getModelOperation=(id:string)=>request<ModelOperation>('/api/models/operations/'+encodeURIComponent(id))
export const cancelModelOperation=(id:string)=>request<{ok:boolean}>('/api/models/operations/'+encodeURIComponent(id)+'/cancel',{method:'POST'})
export async function importGGUF(file:File,model_name:string):Promise<{operation_id:string}>{
 const form=new FormData();form.append('file',file);form.append('model_name',model_name)
 const engineToken=isTauri()?await invoke<string>('get_engine_token'):''
 const response=await fetch(API+'/api/models/ollama/import-gguf',{method:'POST',headers:engineToken?{'X-Nexus-Token':engineToken}:{},body:form})
 if(!response.ok){let message='GGUF import upload failed ('+response.status+')';try{const data=await response.json();message=data.detail||message}catch{}throw new Error(message)}
 return response.json()
}

export type WorkspaceEntry={name:string,path:string,kind:'file'|'folder',size:number|null}
export const getWorkspaceInfo=()=>request<{root:string,local_only:boolean,max_file_bytes:number}>('/api/workspace')
export const getWorkspaceFiles=(directory='.')=>request<{root:string,directory:string,files:WorkspaceEntry[]}>('/api/workspace/files?directory='+encodeURIComponent(directory))
export const readWorkspaceFile=(path:string)=>request<{path:string,content:string,sha256:string}>('/api/workspace/read?path='+encodeURIComponent(path))
export const searchWorkspace=(q:string)=>request<{query:string,matches:{path:string,name:string}[]}>('/api/workspace/search?q='+encodeURIComponent(q))
export const createWorkspaceFile=(path:string,content:string)=>request<{created:boolean,path:string}>('/api/workspace/files',{method:'POST',body:JSON.stringify({path,content})})
export const writeWorkspaceFile=(path:string,content:string,expected_sha256:string)=>request<{updated:boolean,path:string,sha256:string}>('/api/workspace/files',{method:'PUT',body:JSON.stringify({path,content,expected_sha256})})
export const createWorkspaceFolder=(path:string)=>request<{created:boolean,path:string}>('/api/workspace/folders',{method:'POST',body:JSON.stringify({path})})


export type AgentTaskStatus='queued'|'running'|'paused'|'waiting_approval'|'completed'|'failed'|'cancelled'|'interrupted'
export type AgentTask={id:string,prompt:string,provider:string,model:string|null,status:AgentTaskStatus,result:string|null,error:string|null,created_at:string,updated_at:string}
export type AgentTaskEvent={id:number,task_id:string,event_type:string,message:string,created_at:string}
export type AgentApproval={id:string,task_id:string,tool_name:string,arguments_json:string,status:string,expires_at:string,created_at:string}
export const createAgentTask=(prompt:string,provider:string,model:string|null)=>request<{task:AgentTask}>('/api/agent/tasks',{method:'POST',body:JSON.stringify({prompt,provider,model})})
export const getAgentTasks=(limit=100)=>request<{tasks:AgentTask[]}>('/api/agent/tasks?limit='+limit)
export const getAgentTask=(id:string)=>request<{task:AgentTask,approvals:AgentApproval[]}>('/api/agent/tasks/'+encodeURIComponent(id))
export const getAgentTaskEvents=(id:string)=>request<{events:AgentTaskEvent[]}>('/api/agent/tasks/'+encodeURIComponent(id)+'/events')
export const cancelAgentTask=(id:string)=>request<{ok:boolean,status:string}>('/api/agent/tasks/'+encodeURIComponent(id)+'/cancel',{method:'POST'})
export const decideAgentApproval=(taskId:string,approvalId:string,approved:boolean)=>request<{ok:boolean,status:string}>('/api/agent/tasks/'+encodeURIComponent(taskId)+'/approvals/'+encodeURIComponent(approvalId),{method:'POST',body:JSON.stringify({approved})})


export type ComputerSessionState={status:'stopped'|'running'|'paused'|'takeover',reason:string,pointer:{x:number,y:number},last_action:Record<string,unknown>|null}
export type ComputerInspection={active_window:{title:string,bounds:{left:number,top:number,right:number,bottom:number}},elements:{name:string,control_type:string,enabled:boolean,bounds:Record<string,number>}[],screen:{width:number,height:number,mime_type:string,image_base64:string},pointer:{x:number,y:number},perception:string}
export const getComputerSessionState=()=>request<ComputerSessionState>('/api/computer/session')
export const startComputerSession=()=>request<ComputerSessionState>('/api/computer/session/start',{method:'POST'})
export const inspectComputerSession=()=>request<ComputerInspection>('/api/computer/session/inspect',{method:'POST'})
export const pauseComputerSession=()=>request<ComputerSessionState>('/api/computer/session/pause',{method:'POST'})
export const resumeComputerSession=()=>request<ComputerSessionState>('/api/computer/session/resume',{method:'POST'})
export const stopComputerSession=()=>request<ComputerSessionState>('/api/computer/session/stop',{method:'POST'})
export const takeOverComputerSession=()=>request<ComputerSessionState>('/api/computer/session/takeover',{method:'POST'})


export type BusinessProfile={business_name:string,description:string,products_services:string,target_audience:string,brand_voice:string,goals:string,channels:string,working_preferences:string,updated_at:string|null}
export type AgentSchedule={id:string,prompt:string,provider:string,model:string|null,cadence:string,timezone:string,next_run_at:string,enabled:number,created_at:string,updated_at:string}
export const getBusinessProfile=()=>request<{profile:BusinessProfile}>('/api/business-profile')
export const saveBusinessProfile=(profile:Omit<BusinessProfile,'updated_at'>)=>request<{profile:BusinessProfile}>('/api/business-profile',{method:'PUT',body:JSON.stringify(profile)})
export const getAgentSchedules=()=>request<{schedules:AgentSchedule[]}>('/api/agent/schedules')
export const createAgentSchedule=(schedule:{prompt:string,provider:string,model:string|null,cadence:string,run_at:string,timezone:string})=>request<{schedule:AgentSchedule}>('/api/agent/schedules',{method:'POST',body:JSON.stringify(schedule)})
export const setAgentScheduleEnabled=(id:string,enabled:boolean)=>request<{schedule:AgentSchedule}>('/api/agent/schedules/'+encodeURIComponent(id),{method:'PUT',body:JSON.stringify({enabled})})
export const deleteAgentSchedule=(id:string)=>request<{ok:boolean}>('/api/agent/schedules/'+encodeURIComponent(id),{method:'DELETE'})
export const getDailyAgentReport=(date:string)=>request<{date:string,total:number,counts:Record<string,number>,tasks:AgentTask[]}>('/api/agent/reports/daily?date='+encodeURIComponent(date))

export const pauseAgentTask=(id:string)=>request<{ok:boolean,status:string}>('/api/agent/tasks/'+encodeURIComponent(id)+'/pause',{method:'POST'})
export const resumeAgentTask=(id:string)=>request<{ok:boolean,status:string}>('/api/agent/tasks/'+encodeURIComponent(id)+'/resume',{method:'POST'})
