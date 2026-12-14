import {beforeEach,describe,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import WorkspaceExplorer from '../WorkspaceExplorer'

const mocks=vi.hoisted(()=>({
 createWorkspaceFile:vi.fn(),createWorkspaceFolder:vi.fn(),getWorkspaceFiles:vi.fn(),
 getWorkspaceInfo:vi.fn(),readWorkspaceFile:vi.fn(),searchWorkspace:vi.fn(),writeWorkspaceFile:vi.fn(),
}))
vi.mock('../../services/api',()=>mocks)

describe('WorkspaceExplorer',()=>{
 beforeEach(()=>{
  vi.clearAllMocks()
  mocks.getWorkspaceInfo.mockResolvedValue({root:'C:/Users/Test/Goodgift Digital/GGD Nexus/Workspace',local_only:true,max_file_bytes:1000000})
  mocks.getWorkspaceFiles.mockResolvedValue({root:'C:/Workspace',directory:'.',files:[{name:'brief.txt',path:'brief.txt',kind:'file',size:15}]})
  mocks.readWorkspaceFile.mockResolvedValue({path:'brief.txt',content:'Original content',sha256:'a'.repeat(64)})
  mocks.writeWorkspaceFile.mockResolvedValue({updated:true,path:'brief.txt',sha256:'b'.repeat(64)})
 })
 it('saves edits against the exact file version that was read',async()=>{
  render(<WorkspaceExplorer/>)
  fireEvent.click(await screen.findByRole('button',{name:/brief.txt/i}))
  const editor=await screen.findByDisplayValue('Original content')
  fireEvent.change(editor,{target:{value:'Updated content'}})
  fireEvent.click(screen.getByRole('button',{name:/save changes/i}))
  await waitFor(()=>expect(mocks.writeWorkspaceFile).toHaveBeenCalledWith('brief.txt','Updated content','a'.repeat(64)))
  expect(await screen.findByText(/Changes saved/)).toBeInTheDocument()
 })
})
