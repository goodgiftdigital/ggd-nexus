import {useCallback,useEffect,useState} from 'react'
import {FileText,Folder,RefreshCw,Search,Plus,Save,ShieldCheck,File,AlertCircle} from 'lucide-react'
import {createWorkspaceFile,getWorkspaceFiles,getWorkspaceInfo,readWorkspaceFile,searchWorkspace,type WorkspaceEntry} from '../services/api'

export default function WorkspaceExplorer(){
 const [root,setRoot]=useState(''),[entries,setEntries]=useState<WorkspaceEntry[]>([]),[selected,setSelected]=useState(''),[content,setContent]=useState(''),[search,setSearch]=useState(''),[newPath,setNewPath]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false)
 const refresh=useCallback(async()=>{setBusy(true);try{const [info,data]=await Promise.all([getWorkspaceInfo(),getWorkspaceFiles()]);setRoot(info.root);setEntries(data.files);setMessage('')}catch(e){setMessage(e instanceof Error?e.message:'Could not load the local workspace.')}finally{setBusy(false)}},[])
 useEffect(()=>{void refresh()},[refresh])
 const openFile=async(path:string)=>{try{const file=await readWorkspaceFile(path);setSelected(path);setContent(file.content);setMessage('')}catch(e){setMessage(e instanceof Error?e.message:'Could not open this file.')}}
 const runSearch=async()=>{if(!search.trim()){void refresh();return}setBusy(true);try{const result=await searchWorkspace(search);setEntries(result.matches.map(item=>({name:item.name,path:item.path,kind:'file',size:null})));setMessage(result.matches.length+' matching file(s) found.')}catch(e){setMessage(e instanceof Error?e.message:'Search failed.')}finally{setBusy(false)}}
 const createFile=async()=>{if(!newPath.trim())return;setBusy(true);try{const result=await createWorkspaceFile(newPath.trim(),content);setSelected(result.path);setNewPath('');setMessage('File created. Existing files are never overwritten.');await refresh()}catch(e){setMessage(e instanceof Error?e.message:'Could not create file.')}finally{setBusy(false)}}
 return <section className="workspace-page">
  <article className="workspace-panel"><div className="workspace-heading"><h2>Local files</h2><button className="secondary-action" onClick={()=>void refresh()} disabled={busy}><RefreshCw size={13}/> Refresh</button></div>
   <div className="workspace-root"><ShieldCheck size={12} style={{display:'inline',verticalAlign:'middle',marginRight:5}}/>Private on this computer<br/>{root||'Loading workspace location…'}</div>
   <div className="workspace-toolbar"><input value={search} onChange={e=>setSearch(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')void runSearch()}} placeholder="Search file names and text"/><button className="secondary-action" onClick={()=>void runSearch()}><Search size={13}/></button></div>
   <div className="workspace-list">{entries.map(entry=><button key={entry.path} className={'workspace-entry '+(selected===entry.path?'selected':'')} onClick={()=>entry.kind==='file'?void openFile(entry.path):setMessage('Folder browsing is available from the workspace root in this first release.')}><>{entry.kind==='folder'?<Folder size={15}/>:<File size={15}/>}<span>{entry.name}</span><small>{entry.kind==='file'&&entry.size!==null?Math.ceil(entry.size/1024)+' KB':entry.kind}</small></></button>)}</div>
   {!entries.length&&<div className="workspace-empty"><Folder size={25}/><b>This workspace is empty</b><p>Create a text file or add files to the folder shown above.</p></div>}
   {message&&<p className="workspace-message">{message}</p>}
  </article>
  <article className="workspace-panel workspace-editor"><div className="workspace-heading"><h2>{selected||'Create a workspace file'}</h2><FileText size={17} color="#efa04b"/></div>
   {!selected&&<input value={newPath} onChange={e=>setNewPath(e.target.value)} placeholder="File name, e.g. notes/today.txt"/>}
   <textarea value={content} onChange={e=>setContent(e.target.value)} placeholder="Write or inspect a UTF-8 text file…"/>
   {!selected?<button className="primary-action" onClick={()=>void createFile()} disabled={busy||!newPath.trim()}><Plus size={14}/> Create new file</button>:<button className="secondary-action" onClick={()=>{setSelected('');setContent('');setNewPath('')}}><Plus size={14}/> New file</button>}
   <p className="workspace-note"><ShieldCheck size={12} style={{display:'inline',verticalAlign:'middle',marginRight:5}}/>Files stay on this device. Nexus can read and search text files up to 1 MB. New files are created without overwriting existing files.</p>
  </article>
 </section>
}
