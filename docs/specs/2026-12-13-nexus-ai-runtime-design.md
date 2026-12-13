# Nexus AI Runtime Design

**Status:** Proposed for review  
**Base:** `fix/chat-history-startup-race` at `6fdd388aec9f78b237ea7e6528802c28cb34d0e0`  
**Feature branch:** `feat/nexus-ai-runtime`

## Goal

Add a controlled, auditable agent runtime to GGD Nexus while preserving the existing Gemini, OpenRouter, Ollama, provider credential, Model Studio, and conversation features.

The first release is a workspace file assistant. It can list directories, read text files, search text in files, and create new files inside a user-selected workspace. It cannot execute arbitrary shell commands, delete files, send messages, publish content, or modify existing files without a separate explicit approval step.

## User-visible task lifecycle

1. The user selects a workspace folder and asks Nexus to complete a task.
2. Nexus creates a persistent task record and reports that it is planning.
3. The selected provider/model proposes a structured tool call.
4. The runtime validates the tool name and arguments against a registered schema.
5. The workspace service resolves the path and verifies that it remains inside the selected workspace.
6. Read/list/search actions execute within limits. A create-file action is presented for user approval before writing.
7. Nexus records the tool call, approval decision, result summary, and final model response in the task event history.
8. The UI shows task status, activity, pending approval, result, and any recoverable error.

The runtime must not claim a task succeeded until the requested operation and persistence have succeeded.

## Architecture

### Backend modules

- `backend/app/agents/runtime.py` — orchestrates bounded model/tool rounds and task lifecycle. It does not access the filesystem directly.
- `backend/app/agents/schemas.py` — Pydantic request/response models for tasks, tool calls, approvals, and events.
- `backend/app/tools/registry.py` — explicit allow-list of tool definitions, JSON schemas, and handlers.
- `backend/app/tools/workspace.py` — workspace-root management and list/read/search/create operations.
- `backend/app/workspace.py` — canonical path resolution, traversal and symlink containment checks, text/binary detection, and size limits.
- `backend/app/providers/base.py` and provider adapters — add a normalized tool-call generation seam while retaining the existing plain-text `generate` interface for chat.
- `backend/app/storage.py` — task, event, approval, and workspace metadata persistence in the existing local SQLite database.
- `backend/app/main.py` — task/workspace/approval API endpoints; existing chat/provider endpoints remain compatible.

### Frontend

- Add a Runtime task view and workspace selector to the existing navigation.
- Add task composer, selected provider/model controls, live task status, event timeline, approval card, and final result view.
- Extend `frontend/src/services/api.ts` with typed task/workspace/event/approval endpoints.
- Keep current AI Command, AI Settings, and Model Studio behavior intact.

## Initial tool contract

| Tool | Behavior | Permission |
|---|---|---|
| `workspace.list_files` | List entries under a relative directory | Automatic |
| `workspace.read_file` | Read a bounded UTF-8 text file | Automatic |
| `workspace.search_files` | Search text in eligible files under a bounded traversal | Automatic |
| `workspace.create_file` | Create a new file; never overwrite an existing file | Explicit approval |

No shell/terminal tool, delete tool, existing-file edit tool, network tool, browser tool, or arbitrary Python execution is registered in this milestone.

## Security boundaries

- The workspace root is explicitly selected by the user and stored locally. No workspace is silently inferred from the process working directory.
- All tool paths are relative to the selected root. Reject absolute paths, parent traversal, and any resolved path (including symlink targets) outside the root.
- Do not follow symlinks during recursive listing/search. Re-check resolved paths immediately before I/O.
- Apply bounded file sizes, result counts, traversal depth, and execution time. Return clear truncation/limit notices.
- Read only supported text encodings; do not expose raw binary or executable content as text.
- Create-file uses exclusive creation semantics so an existing file cannot be overwritten between approval and execution.
- Approval is bound to a specific task, tool name, normalized relative path, and content hash. Expired, replayed, mismatched, or already-consumed approvals are rejected.
- Store no provider secrets in task records, events, prompts, or logs.
- The local engine remains loopback-bound. CORS is not treated as authentication; per-launch engine authentication is a separate required hardening item before exposing any new runtime API beyond the local desktop boundary.
- Model output is untrusted input. Only registered tools and validated arguments can execute.

## Provider/tool-call behavior

The existing adapters currently expose text generation only. Add a separate normalized method for tool-capable requests; do not change the current chat contract.

- OpenAI-compatible providers may use the standard chat-completions tool-call format.
- Gemini uses its native function-calling request/response format.
- Ollama support is conditional on the selected model and server API behavior. Do not infer support from the provider name alone.
- A capability check must identify unsupported selected models before starting an agent task, with a clear UI explanation.
- Tool calls must be parsed from structured provider response fields, never scraped from free-form assistant prose.
- Bound the number of model/tool rounds and total task duration. Stop safely on malformed calls, unsupported calls, provider errors, or repeated no-progress loops.
- Existing normal chat continues to use the current plain-text adapter methods.

## Persistence and API outline

Persist tasks and append-only task events in SQLite. Store approval state and enough normalized arguments to audit actions, while avoiding full file contents in event logs. Task records include provider/model, status, timestamps, selected workspace, and final summary. Event records include event type, concise message, and structured non-secret metadata.

Proposed endpoints:
- `GET/PUT /api/workspace` — read/set the user-selected workspace root.
- `GET /api/workspace/files` — list relative entries.
- `POST /api/agent/tasks` — create and start a task.
- `GET /api/agent/tasks` and `GET /api/agent/tasks/{task_id}` — list and inspect tasks.
- `GET /api/agent/tasks/{task_id}/events` — retrieve task timeline.
- `POST /api/agent/tasks/{task_id}/approvals/{approval_id}` — approve or reject a pending create-file operation.
- `POST /api/agent/tasks/{task_id}/cancel` — request cancellation.

Endpoint names and response schemas should be finalized in the implementation plan after checking the existing API conventions. Task execution must not block the HTTP request while waiting for the full model/tool loop.

## Failure behavior

- Provider unavailable or unsupported model: task becomes failed with a safe, actionable explanation; no tool executes.
- Invalid tool name/arguments: reject the call, record the rejection, and allow only a bounded correction round.
- Workspace missing or changed: pause/fail without falling back to another directory.
- Path escape, symlink escape, or size/time limit: reject safely and record the reason.
- User rejects approval: mark the action rejected and let the model produce a final response without executing it.
- App shutdown: persist current task state as interrupted; do not automatically replay pending write approvals on restart.
- SQLite failure: do not report a task/action as completed if its required audit event cannot be persisted.

## Test strategy

- Unit tests for workspace root containment, traversal, symlink escapes, binary/encoding handling, file-size limits, search limits, and exclusive create behavior.
- Registry tests proving unknown tools and invalid arguments cannot reach handlers.
- Provider adapter tests for structured tool-call parsing, unsupported capability, malformed responses, and preservation of existing plain-text chat behavior.
- Runtime tests for bounded loops, provider errors, approvals, rejection, cancellation, interruption, and event persistence.
- API tests for task lifecycle and authorization/approval binding.
- Frontend tests for task status transitions, approval confirmation, and error states.
- Run backend unittest suite, frontend lint/typecheck/build, and Windows desktop packaging workflow. The currently observed PR #2 workflow fails during backend persistence tests; diagnose and resolve that pre-existing failure before treating a new installer build as validated.

## Out of scope for this milestone

Arbitrary shell commands, file deletion, editing existing files, browser/computer automation, messaging, publishing, scheduled agents, cloud sync, multi-user collaboration, and remote engine access.

## Product decisions held for implementation

1. Workspace selection UX: use a native Tauri folder picker if the current Tauri command bridge supports it; otherwise implement a narrowly scoped backend folder-selection bridge rather than accepting arbitrary paths typed into the UI.
2. Create-file approval UX: approval displays the exact relative path and full proposed content before the user confirms. No overwrite option is offered.
3. Task execution: use a persisted task record with background execution and explicit cancellation; interrupted tasks on restart remain interrupted and are not replayed.
