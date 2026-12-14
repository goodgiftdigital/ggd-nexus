import {useCallback,useEffect,useState} from 'react'
import {FileText,Folder,RefreshCw,Search,Plus,Save,ShieldCheck,File,AlertCircle,ArrowLeft,FolderPlus} from 'lucide-react'
import {createWorkspaceFile,createWorkspaceFolder,getWorkspaceFiles,getWorkspaceInfo,readWorkspaceFile,searchWorkspace,writeWorkspaceFile,type WorkspaceEntry} from '../services/api'

export default function WorkspaceExplorer(){
 const [root,setRoot]=useState('')
 const [directory,setDirectory]=useState('.')
 const [entries,setEntries]=useState<WorkspaceEntry[]>([])
 const [selected,setSelected]=useState('')
 const [fileHash,setFileHash]=useState('')
 const [content,setContent]=useState('')
 const [search,setSearch]=useState('')
 const [newPath,setNewPath]=useState('')
 const [folderPath,setFolderPath]=useState('')
 const [message,setMessage]=useState('')
 const [busy,setBusy]=useState(false)
 const refresh=useCallback(async()=>{
  setBusy(true)
  try{const [info,data]=await Promise.all([getWorkspaceInfo(),getWorkspaceFiles(directory)]);setRoot(info.root);setEntries(data.files);setMessage('')}
  catch(e){setMessage(e instanceof Error?e.message:'Could not load the local workspace.')}
  finally{setBusy(false)}
 },[directory])
 useEffect(()=>{void refresh()},[refresh])
 const openFile=async(path:string)=>{
  try{const file=await readWorkspaceFile(path);setSelected(path);setContent(file.content);setFileHash(file.sha256);setMessage('')}
  catch(e){setMessage(e instanceof Error?e.message:'Could not open this file.')}
 }
 const openEntry=(entry:WorkspaceEntry)=>{
  if(entry.kind==='folder'){setDirectory(entry.path);setSelected('');setFileHash('');setContent('');setSearch('')}
  else{void openFile(entry.path)}
 }
 const goUp=()=>{if(directory==='.')return;const parts=directory.split('/');parts.pop();setDirectory(parts.join('/')||'.');setSelected('');setFileHash('');setContent('')}
 const runSearch=async()=>{
  if(!search.trim()){void refresh();return}
  setBusy(true)
  try{const result=await searchWorkspace(search);setEntries(result.matches.map(item=>({name:item.name,path:item.path,kind:'file',size:null})));setMessage(result.matches.length+' matching file(s) found.')}
  catch(e){setMessage(e instanceof Error?e.message:'Search failed.')}
  finally{setBusy(false)}
 }
 const createFile=async()=>{
  if(!newPath.trim())return
  setBusy(true)
  try{const path=directory==='.'?newPath.trim():directory+'/'+newPath.trim();const result=await createWorkspaceFile(path,content);setSelected(result.path);setNewPath('');await openFile(result.path);await refresh();setMessage('File created. Existing files are never overwritten.')}
  catch(e){setMessage(e instanceof Error?e.message:'Could not create file.')}
  finally{setBusy(false)}
 }
 const saveFile=async()=>{
  if(!selected||!fileHash)return
  setBusy(true)
  try{const result=await writeWorkspaceFile(selected,content,fileHash);setFileHash(result.sha256);setMessage('Changes saved. Nexus verified the file had not changed since it was opened.');await refresh()}
  catch(e){setMessage(e instanceof Error?e.message:'Could not save this file. Read it again before retrying.')}
  finally{setBusy(false)}
 }
 const createFolder=async()=>{
  if(!folderPath.trim())return
  setBusy(true)
  try{const path=directory==='.'?folderPath.trim():directory+'/'+folderPath.trim();await createWorkspaceFolder(path);setFolderPath('');await refresh();setMessage('Folder created.')}
  catch(e){setMessage(e instanceof Error?e.message:'Could not create folder.')}
  finally{setBusy(false)}
 }
 return <section className="workspace-page">
  <article className="workspace-panel">
   <div className="workspace-heading"><div><h2>Local files</h2><small>{directory==='.'?'Workspace root':directory}</small></div><div className="workspace-heading-actions">{directory!=='.'&&<button className="secondary-action" onClick={goUp}><ArrowLeft size={13}/> Up</button>}<button className="secondary-action" onClick={()=>void refresh()} disabled={busy}><RefreshCw size={13}/> Refresh</button></div></div>
   <div className="workspace-root"><ShieldCheck size={12} style={{display:'inline',verticalAlign:'middle',marginRight:5}}/>Private on this computer<br/>{root||'Loading workspace location…'}</div>
   <div className="workspace-toolbar"><input value={search} onChange={e=>setSearch(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')void runSearch()}} placeholder="Search file names and text"/><button className="secondary-action" onClick={()=>void runSearch()}><Search size={13}/></button></div>
   <div className="workspace-list">{entries.map(entry=><button key={entry.path} className={'workspace-entry '+(selected===entry.path?'selected':'')} onClick={()=>openEntry(entry)}>{entry.kind==='folder'?<Folder size={15}/>:<File size={15}/>}<span>{entry.name}</span><small>{entry.kind==='file'&&entry.size!==null?Math.ceil(entry.size/1024)+' KB':entry.kind}</small></button>)}</div>
   {!entries.length&&<div className="workspace-empty"><Folder size={25}/><b>This folder is empty</b><p>Create a folder or text file, or copy files into the workspace folder shown above.</p></div>}
   <div className="workspace-create-folder"><input value={folderPath} onChange={e=>setFolderPath(e.target.value)} placeholder="New folder name"/><button className="secondary-action" onClick={()=>void createFolder()} disabled={busy||!folderPath.trim()}><FolderPlus size={13}/> Create folder</button></div>
   {message&&<p className="workspace-message">{message}</p>}
  </article>
  <article className="workspace-panel workspace-editor">
   <div className="workspace-heading"><h2>{selected||'Create a workspace file'}</h2><FileText size={17} color="#efa04b"/></div>
   {!selected&&<input value={newPath} onChange={e=>setNewPath(e.target.value)} placeholder="File name, e.g. notes/today.txt"/>}
   <textarea value={content} onChange={e=>setContent(e.target.value)} placeholder="Write or inspect a UTF-8 text file…"/>
   {!selected?<button className="primary-action" onClick={()=>void createFile()} disabled={busy||!newPath.trim()}><Plus size={14}/> Create new file</button>:<div className="workspace-editor-actions"><button className="primary-action" onClick={()=>void saveFile()} disabled={busy||!fileHash}><Save size={14}/> Save changes</button><button className="secondary-action" onClick={()=>{setSelected('');setFileHash('');setContent('');setNewPath('')}}><Plus size={14}/> New file</button></div>}
   <p className="workspace-note"><ShieldCheck size={12} style={{display:'inline',verticalAlign:'middle',marginRight:5}}/>Files stay on this device. Nexus reads UTF-8 text up to 1 MB. Edits are protected by a file-version hash; new files never overwrite existing files.</p>
  </article>
 </section>
}
