# GGD Nexus AI Employee Implementation Plan

> **For agentic workers:** Use the host's available task-by-task implementation workflow. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the first reliable GGD Nexus AI employee milestone: persistent background tasks, safe workspace tools, real Windows desktop perception/control, and a live monitor, without regressing existing provider or chat features.

**Architecture:** Keep the existing FastAPI sidecar, SQLite persistence, provider adapters, React/Tauri desktop shell, and add isolated task-runtime and Windows computer-use modules. The runtime plans bounded structured actions; the Windows service executes only allow-listed actions using Windows UI Automation first and computer vision only as a fallback, with real input events and post-action verification. A background monitor surfaces actual task/session state. Business profiles, recurring schedules, YouTube/WhatsApp/storefront integrations, and digital-product fulfilment remain later phases with explicit interfaces, not simulated first-release features.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, SQLAlchemy/SQLite, httpx, React 18, TypeScript, Vite, Tauri v2, Rust, Windows UI Automation/Win32 APIs, GitHub Actions Windows runner.

## Global Constraints

- Work only on `feat/nexus-ai-runtime`; do not merge PR #2 or modify `main` or `fix/chat-history-startup-race`.
- Preserve Gemini, OpenRouter, Ollama, custom OpenAI-compatible providers, secure credential storage, Ollama Model Studio, and persistent chat history.
- Normal chat remains plain-text and must not require tool-calling capability.
- The model never executes arbitrary shell commands, arbitrary Python, arbitrary OS APIs, or unregistered tools.
- Windows UI Automation/Accessibility is the primary semantic perception method; computer vision is a fallback for inaccessible/visual-only controls. Actual pointer and keyboard events must come from the real controller.
- One active AI controller owns the desktop session. Manual user input triggers takeover and suspends AI input. Pause and stop must remain available.
- Do not bypass UAC, secure desktop, MFA, CAPTCHAs, application permissions, or service security controls.
- Screen capture stays local by default. Sending screenshots to a cloud model requires a clear provider disclosure and user setting.
- Sensitive actions (payments, purchases, transfers, destructive changes, account/security changes, and out-of-scope communications/publishing) require explicit, action-specific approval. Approval is invalid if action details change.
- No payment, WhatsApp, YouTube, browser-publishing, recurring schedule, or digital-product fulfilment feature may be represented as operational until its own integration and end-to-end test exist.
- Never report success unless the target outcome is verified and the corresponding audit event is persisted.
- Use small independently testable commits. Add a focused failing test before implementation and run focused plus integration checks after each task.

---

### Task 1: Re-establish a green Windows CI baseline

**Files:**
- Inspect/modify: `backend/app/provider_config.py`
- Inspect/modify: `backend/app/models/ollama_manager.py`
- Inspect/modify: `backend/tests/test_provider_config.py`
- Inspect/modify: `backend/tests/test_ollama_manager.py`
- Inspect: `.github/workflows/windows-build.yml`

**Interfaces:**
- Preserve existing provider configuration functions and Ollama manager public functions: `get_all_configs`, `get_config`, `save_config`, `list_installed_models`, `start_pull`, `get_operation`, `cancel_operation`.
- The workflow remains `python -m unittest discover -s tests -v` from `backend`.

- [ ] **Step 1: Add focused regression coverage**
  - Keep tests for default Ollama configuration, provider persistence without secret fields, and remote HTTP rejection.
  - Make the pull-progress test assert that streamed progress values are retained even when the final stream record only contains a terminal status.
  - Add a stream-failure test asserting the operation ends in `failed` with a safe message and does not report completion.

- [ ] **Step 2: Verify the current branch's actual failures**
  - Run: `cd backend && python -m unittest discover -s tests -v`
  - Expected: reproduce any remaining current-head failure. The historical run `48834910677` used an older commit and showed three provider-config import errors plus one Ollama progress assertion; current `provider_config.py` already places the future import first, so do not reintroduce or unnecessarily rewrite that fix.

- [ ] **Step 3: Fix only confirmed regressions**
  - Inspect the mocked HTTPX streaming behavior and the real Ollama newline-delimited JSON handling.
  - Ensure each valid progress record updates completed/total and a final status-only record does not reset those values.
  - Ensure stream exceptions transition the operation to failed and all task/cancel bookkeeping is cleaned up.
  - Preserve cancellation semantics and the existing provider-config defaults.

- [ ] **Step 4: Verify**
  - Run: `cd backend && python -m unittest discover -s tests -v`
  - Expected: all current backend tests pass on the feature branch.

- [ ] **Step 5: Verify the Windows workflow**
  - Run the existing Windows build workflow on `feat/nexus-ai-runtime`.
  - Expected: backend tests pass and packaging proceeds beyond the former persistence-test gate. Installer success is not claimed until the workflow completes successfully.

- [ ] **Step 6: Commit**
  - `git add backend/app/provider_config.py backend/app/models/ollama_manager.py backend/tests/test_provider_config.py backend/tests/test_ollama_manager.py`
  - `git commit -m "fix: restore Windows backend test baseline"`

---

### Task 2: Add the persistent task and safe workspace runtime

**Files:**
- Create: `backend/app/agents/__init__.py`
- Create: `backend/app/agents/schemas.py`
- Create: `backend/app/agents/runtime.py`
- Create: `backend/app/tools/__init__.py`
- Create: `backend/app/tools/registry.py`
- Create: `backend/app/tools/workspace.py`
- Create: `backend/app/workspace.py`
- Modify: `backend/app/storage.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_workspace.py`
- Create: `backend/tests/test_agent_runtime.py`
- Create: `backend/tests/test_agent_api.py`

**Interfaces:**
- `WorkspaceService(root: Path)`: `list_files(relative_dir: str = ".")`, `read_file(relative_path: str)`, `search_files(query: str, relative_dir: str = ".")`, `create_file(relative_path: str, content: str)`.
- `ToolRegistry.register(name, schema, handler, permission)`, `ToolRegistry.get(name)`, `ToolRegistry.execute(name, arguments, context)`.
- `AgentRuntime.create_task(request)`, `AgentRuntime.get_task(task_id)`, `AgentRuntime.cancel_task(task_id)`; execution is background-owned and persisted.
- API: `GET/PUT /api/workspace`, `GET /api/workspace/files`, `POST /api/agent/tasks`, `GET /api/agent/tasks`, `GET /api/agent/tasks/{task_id}`, `GET /api/agent/tasks/{task_id}/events`, `POST /api/agent/tasks/{task_id}/cancel`, and task-bound approval endpoints.
- Initial registry exposes only `workspace.list_files`, `workspace.read_file`, `workspace.search_files`, and `workspace.create_file`; create-file requires approval and exclusive creation.

- [ ] **Step 1: Add failing workspace security tests**
  - Assert relative file listing/read/search works inside a temporary workspace.
  - Assert absolute paths, parent traversal, symlink escapes, binary files, oversized files, and over-depth traversal are rejected safely.
  - Assert create-file never overwrites an existing file, including a race where the file appears after approval.

- [ ] **Step 2: Verify**
  - Run: `cd backend && python -m unittest discover -s tests -p test_workspace.py -v`
  - Expected: new tests fail because the workspace service is not implemented.

- [ ] **Step 3: Implement workspace service and registry**
  - Canonicalize the selected root and every target path immediately before I/O.
  - Reject absolute paths, parent traversal, symlink traversal, and resolved targets outside the root.
  - Apply explicit limits for bytes, result count, traversal depth, and elapsed time.
  - Read supported UTF-8 text only; report binary/encoding errors without returning file bytes.
  - Create files with exclusive-create semantics. No delete or edit-existing-file tool is registered.
  - Validate tool name and JSON arguments before dispatch; unknown tools never reach handlers.

- [ ] **Step 4: Verify workspace tests**
  - Run: `cd backend && python -m unittest tests.test_workspace -v`
  - Expected: all path-containment, size, encoding, and exclusive-create tests pass.

- [ ] **Step 5: Add persistent task/event/approval tests**
  - Assert task creation, status transitions, append-only events, cancellation, task listing, and event retrieval persist across storage reinitialization.
  - Assert approval is bound to task, tool, normalized path, and content hash; expired, replayed, rejected, consumed, or changed approvals cannot write.
  - Assert a task cannot report completion if its required audit write fails.
  - Assert interrupted tasks on startup are marked interrupted and pending approvals are not replayed.

- [ ] **Step 6: Implement storage, runtime, and API**
  - Add SQLite tables and indexes for tasks, task events, approvals, and workspace metadata without changing existing conversation/provider tables.
  - Use bounded execution rounds and duration; model output is untrusted structured data.
  - Keep task execution outside the request lifecycle. Persist state before and after every meaningful operation.
  - Use FastAPI lifespan/startup recovery compatible with the existing app startup and preserve all current routes.

- [ ] **Step 7: Verify backend integration**
  - Run: `cd backend && python -m unittest discover -s tests -v`
  - Expected: existing provider/chat/Model Studio tests and new workspace/task/API tests all pass.

- [ ] **Step 8: Commit**
  - `git add backend/app/agents backend/app/tools backend/app/workspace.py backend/app/storage.py backend/app/main.py backend/tests`
  - `git commit -m "feat: add persistent safe agent task runtime"`

---

### Task 3: Add provider-neutral structured action calls

**Files:**
- Modify: `backend/app/providers/base.py`
- Modify: `backend/app/providers/gemini.py`
- Modify: `backend/app/providers/openai_compatible.py`
- Modify: `backend/app/providers/ollama.py`
- Modify: `backend/app/chat.py`
- Create: `backend/tests/test_provider_tool_calls.py`

**Interfaces:**
- Add a normalized result type, e.g. `ToolCallResponse(text: str | None, tool_calls: list[ToolCall])`, with `ToolCall(id, name, arguments)`.
- Add a separate provider method `generate_with_tools(config, messages, tools, secret=None)`; keep `generate(...)->str` unchanged.
- Agent runtime consumes only normalized structured tool calls and provider capability results.

- [ ] **Step 1: Add failing adapter tests**
  - OpenAI-compatible: parse structured `tool_calls`, reject malformed arguments, preserve tool-call IDs, and handle text-only completion.
  - Gemini: parse native `functionCall` parts and return function responses in the provider's required conversation format.
  - Ollama: test structured tool-call support only when the selected model/server response demonstrates it; unsupported responses return a clear capability error.
  - Verify no plain-text chat request contains tool schemas and no normal chat behavior changes.

- [ ] **Step 2: Verify**
  - Run: `cd backend && python -m unittest discover -s tests -p test_provider_tool_calls.py -v`
  - Expected: tests fail because the structured tool-call interface is absent.

- [ ] **Step 3: Implement normalized provider methods**
  - Use each provider's documented structured tool/function-call fields.
  - Never scrape JSON or tool instructions out of free-form prose.
  - Reject unknown tool names and malformed/non-object arguments before runtime dispatch.
  - Bound tool-call count and provider response size.
  - Capability-check selected model/provider before starting a task.

- [ ] **Step 4: Verify focused and regression tests**
  - Run: `cd backend && python -m unittest discover -s tests -v`
  - Expected: structured-call tests pass and existing text generation/provider tests remain green.

- [ ] **Step 5: Commit**
  - `git add backend/app/providers backend/app/chat.py backend/tests/test_provider_tool_calls.py`
  - `git commit -m "feat: add structured provider tool calling"`

---

### Task 4: Build the Windows Computer Use service

**Files:**
- Create: `backend/app/computer_use/__init__.py`
- Create: `backend/app/computer_use/session.py`
- Create: `backend/app/computer_use/accessibility.py`
- Create: `backend/app/computer_use/capture.py`
- Create: `backend/app/computer_use/input.py`
- Create: `backend/app/computer_use/actions.py`
- Create: `backend/tests/test_computer_use_contract.py`
- Modify: `backend/requirements.txt`
- Modify: `backend/app/main.py`
- Modify: `.github/workflows/windows-build.yml`

**Interfaces:**
- Proposed Windows dependencies: `pywinauto` (UIA backend), `pywin32` (Windows COM/input support where required), `mss` (screen capture), and a narrowly scoped input adapter. Dependency selection must be confirmed by a Windows proof-of-concept before broad integration.
- `ComputerUseSession.start(), `inspect()`, `execute(action)`, `pause()`, `resume()`, `stop()`, `take_over()`, and `get_state()`.
- `inspect()` returns a structured active-window description, bounded UI Automation element tree, screenshot metadata/frame, and perception provenance.
- `execute(action)` accepts only a typed allow-list: inspect, focus permitted window, click accessible element, click validated screen coordinate, type text, key press from an allow-list, scroll, and bounded wait.
- Runtime invokes the service through an authenticated loopback-only interface; it does not call raw Win32 or UI Automation APIs directly.

- [ ] **Step 1: Add contract and policy tests**
  - Assert unsupported actions, unknown keys, out-of-bounds coordinates, stale window targets, and excessive input sequences are rejected.
  - Assert pause/stop/takeover suspend new AI input immediately.
  - Assert user input triggers takeover and the AI controller cannot race the user.
  - Assert secure desktop/UAC surfaces are identified as unavailable and never automated.
  - Assert each action produces a correlated event and must be verified before it is marked successful.

- [ ] **Step 2: Verify**
  - Run: `cd backend && python -m unittest discover -s tests -p test_computer_use_contract.py -v`
  - Expected: tests fail because the computer-use session is not implemented.

- [ ] **Step 3: Implement Windows perception**
  - Use Windows UI Automation/Accessibility as the primary source for windows, controls, names, roles, bounds, enabled state, and supported patterns.
  - Capture the active desktop locally with a Windows-compatible capture backend.
  - Use computer vision only when UI Automation cannot identify the target or when visual cross-checking is needed; preserve confidence and provenance.
  - On non-Windows platforms, expose an explicit unsupported-platform result rather than silently substituting a fake controller.

- [ ] **Step 4: Implement real input and session ownership**
  - Dispatch real Windows mouse/keyboard input through a single session owner.
  - Validate active window identity and target bounds immediately before action.
  - Detect manual user input and suspend AI control; provide pause, stop, and explicit resume/takeover transitions.
  - Do not automate secure desktop, UAC, login screens, or bypass application permission prompts.
  - Require local engine authentication before exposing screen or input endpoints. Keep captured frames local unless the user has enabled cloud visual analysis.

- [ ] **Step 5: Verify on Windows**
  - Run focused unit tests on the GitHub Windows runner and a disposable interactive Windows test session.
  - Expected: the service identifies a test window, reads a button through UI Automation, captures a frame, clicks a harmless test control, verifies the resulting state, and demonstrates pause/stop/takeover.
  - If interactive desktop access is unavailable in CI, mark that portion as requiring a packaged-app manual QA run; do not claim it passed from mocked tests.

- [ ] **Step 6: Commit**
  - `git add backend/app/computer_use backend/tests/test_computer_use_contract.py backend/requirements.txt backend/app/main.py .github/workflows/windows-build.yml`
  - `git commit -m "feat: add Windows computer use service"`

---

### Task 5: Add the AI Employee UI and live background monitor

**Files:**
- Create: `frontend/src/components/AgentTaskCenter.tsx`
- Create: `frontend/src/components/ComputerUseMonitor.tsx`
- Create: `frontend/src/components/TaskActivityFeed.tsx`
- Create: `frontend/src/components/__tests__/AgentTaskCenter.test.tsx`
- Create: `frontend/src/components/__tests__/ComputerUseMonitor.test.tsx`
- Modify: `frontend/package.json`
- Modify: `src-tauri/Cargo.toml`
- Modify: `src-tauri/src/main.rs`
- Modify: `src-tauri/capabilities/default.json`
- Modify: `frontend/src/services/api.ts`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/styles.css`

**Interfaces:**
- Typed API methods for workspace selection, task create/list/detail/events/cancel, approval decisions, and computer-use session state/control.
- Use the Tauri dialog plugin's native directory picker; do not ask users to type arbitrary workspace paths. Add `tauri-plugin-dialog` to `src-tauri/Cargo.toml`, register it in `src-tauri/src/main.rs`, and grant only the folder-open permission in `src-tauri/capabilities/default.json`.
- Task monitor consumes persisted task/event state plus live session updates; it must recover from reconnect by fetching current state. Use an authenticated local WebSocket for task events and bounded screen-frame updates; fetch current state after reconnect.
- UI controls: start task, pause, stop, take over, resume, inspect live screen, and approve/reject an exact pending action.

- [ ] **Step 1: Add UI behavior tests**
  - Add Vitest, jsdom, and React Testing Library scripts/dependencies to the frontend package.
  - Test task state rendering, event ordering, reconnect refresh, empty/error states, and date-ready event model.
  - Test monitor actions call the corresponding API and never optimistically claim a pause/stop/approval succeeded before the server response.
  - Test approval card displays exact action details and invalidates if the server reports changed details.

- [ ] **Step 2: Verify**
  - Run: `npm run test --prefix frontend`
  - Expected before implementation: the new task/monitor tests fail because the components and API state transitions are not implemented.

- [ ] **Step 3: Implement task center and monitor**
  - Add an AI Employee navigation view without removing existing AI Command, AI Settings, Model Studio, Workflows, Approvals, or Workspace entries.
  - Use the native Tauri folder picker to set the workspace. Add a Tauri command that exposes the per-launch engine token to the trusted frontend only; attach it to authenticated local task/computer-use API and WebSocket requests.
  - Add a compact background activity panel that remains accessible across Nexus views.
  - Show real screen frames with a clearly distinguished AI pointer overlay positioned from actual controller coordinates; show action state separately from user pointer activity.
  - Show task status, active window, action feed, provider/model, elapsed time, errors, and pending approval.
  - Allow the monitor to collapse without cancelling the task.
  - Provide explicit pause, stop, manual takeover, and resume controls.

- [ ] **Step 4: Verify frontend**
  - Run: `npm run test --prefix frontend`
  - Expected: all task center and monitor tests pass.
  - Run: `npm run build --prefix frontend`
  - Expected: TypeScript and Vite production build complete successfully.

- [ ] **Step 5: Verify complete app**
  - Run: `cd backend && python -m unittest discover -s tests -v`
  - Run: `npm run test --prefix frontend`
  - Run: `npm run build --prefix frontend`
  - Run: `npm run desktop:build` on Windows.
  - Expected: all backend tests pass, frontend bundle builds, and Tauri produces the NSIS installer with the Python sidecar.

- [ ] **Step 6: Commit**
  - `git add frontend/src/components/AgentTaskCenter.tsx frontend/src/components/ComputerUseMonitor.tsx frontend/src/components/TaskActivityFeed.tsx frontend/src/services/api.ts frontend/src/App.tsx frontend/src/styles.css`
  - `git commit -m "feat: add AI employee task center and live monitor"`

---

## Later implementation plans (not included in this first milestone)

These are intentionally separate plans because each introduces its own external contracts, credentials, permissions, and end-to-end tests:

1. **Business profile and schedules:** editable business context, one-time/recurring jobs, Africa/Lagos scheduling, missed-run policy, idempotent run records, quiet hours, date-filtered history, and daily summaries.
2. **Business integrations:** YouTube, supported messaging/customer channels, email, storefronts, digital-product delivery, and customer support. Each connector must be explicitly connected and scope-limited.
3. **Advanced business workflows:** reusable workflows, multiple specialized agents, reporting, and controlled handoffs.

## Unresolved externally observable decisions

1. **Desktop session availability:** Should Nexus keep the AI worker running when the main window is minimized, and should it optionally start with Windows? Recommended: keep the engine running while Nexus is open/minimized; Windows startup remains an opt-in setting in a later milestone.
2. **Manual takeover recovery:** After user input takes control, should the current task remain paused until the user explicitly resumes it, or should Nexus re-inspect the screen and offer a safe continuation? Recommended: pause and require explicit resume.
3. **Cloud visual analysis:** Should screenshot/frame submission to Gemini/OpenRouter be disabled by default with an explicit per-provider opt-in? Recommended: disabled by default; local UI Automation and local vision remain available where implemented.
