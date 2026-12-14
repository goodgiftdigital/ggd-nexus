import {beforeEach,describe,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import ComputerUseMonitor from '../components/ComputerUseMonitor'

const mocks=vi.hoisted(()=>({
 getComputerSessionState:vi.fn(),
 inspectComputerSession:vi.fn(),
 startComputerSession:vi.fn(),
 pauseComputerSession:vi.fn(),
 resumeComputerSession:vi.fn(),
 stopComputerSession:vi.fn(),
 takeOverComputerSession:vi.fn(),
}))
vi.mock('../services/api',()=>mocks)

describe('ComputerUseMonitor',()=>{
 beforeEach(()=>{
  vi.clearAllMocks()
  mocks.getComputerSessionState.mockResolvedValue({status:'stopped',reason:'Not started',pointer:{x:0,y:0},last_action:null})
  mocks.startComputerSession.mockResolvedValue({status:'running',reason:'Active',pointer:{x:20,y:30},last_action:null})
  mocks.inspectComputerSession.mockResolvedValue({
   active_window:{title:'Notepad',bounds:{left:0,top:0,right:1000,bottom:700}},
   elements:[{name:'Editor',control_type:'Edit',enabled:true,bounds:{left:0,top:0,right:500,bottom:400}}],
   screen:{width:1000,height:700,mime_type:'image/jpeg',image_base64:'ZmFrZQ=='},
   pointer:{x:20,y:30},perception:'Windows UI Automation + local screen capture',
  })
 })
 it('starts a real session through the engine API and displays its screen frame',async()=>{
  render(<ComputerUseMonitor/>)
  expect(await screen.findByText('Desktop monitor is inactive')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:/start session/i}))
  await waitFor(()=>expect(mocks.startComputerSession).toHaveBeenCalledTimes(1))
  expect(await screen.findByAltText('Live Windows desktop preview')).toBeInTheDocument()
  expect(screen.getByText('Notepad')).toBeInTheDocument()
 })
})
