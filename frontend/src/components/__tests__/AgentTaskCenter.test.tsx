import {beforeEach,describe,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import AgentTaskCenter from '../AgentTaskCenter'

const mocks=vi.hoisted(()=>({
 cancelAgentTask:vi.fn(),createAgentTask:vi.fn(),decideAgentApproval:vi.fn(),
 getAgentTask:vi.fn(),getAgentTaskEvents:vi.fn(),getAgentTasks:vi.fn(),
 pauseAgentTask:vi.fn(),resumeAgentTask:vi.fn(),
}))
vi.mock('../../../services/api',()=>mocks)
vi.mock('../ComputerUseMonitor',()=>({default:()=>null}))
vi.mock('../BusinessAutomationPanel',()=>({default:()=>null}))

describe('AgentTaskCenter task controls',()=>{
 let status:'running'|'paused'
 const task=()=>({id:'task-1',prompt:'Prepare my business report',provider:'gemini',model:null,status,result:null,error:null,created_at:'2026-12-14 10:00:00',updated_at:'2026-12-14 10:00:00'})
 beforeEach(()=>{
  vi.clearAllMocks();status='running'
  mocks.getAgentTasks.mockImplementation(async()=>({tasks:[task()]}))
  mocks.getAgentTask.mockImplementation(async()=>({task:task(),approvals:[]}))
  mocks.getAgentTaskEvents.mockResolvedValue({events:[]})
  mocks.pauseAgentTask.mockImplementation(async()=>{status='paused';return {ok:true,status}})
  mocks.resumeAgentTask.mockImplementation(async()=>{status='running';return {ok:true,status}})
 })
 it('lets the user pause a running task and resume a paused task',async()=>{
  mocks.getAgentTasks.mockImplementation(async()=>({tasks:[{...task(),status}]}))
  mocks.getAgentTask.mockImplementation(async()=>({task:{...task(),status},approvals:[]}))
  render(<AgentTaskCenter/>)
  const taskButton=await screen.findByRole('button',{name:/Prepare my business report/i})
  fireEvent.click(taskButton)
  fireEvent.click(await screen.findByRole('button',{name:/Pause task/i}))
  await waitFor(()=>expect(mocks.pauseAgentTask).toHaveBeenCalledWith('task-1'))
  fireEvent.click(await screen.findByRole('button',{name:/Resume task/i}))
  await waitFor(()=>expect(mocks.resumeAgentTask).toHaveBeenCalledWith('task-1'))
 })
})
