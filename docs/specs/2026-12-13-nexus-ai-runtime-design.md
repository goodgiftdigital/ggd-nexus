# GGD Nexus — AI Employee & Computer Use Design

**Status:** Revised proposal for user review  
**Feature branch:** `feat/nexus-ai-runtime`  
**Base:** `fix/chat-history-startup-race` at `6fdd388aec9f78b237ea7e6528802c28cb34d0e0`

## Product goal

GGD Nexus is an AI employee for a user's Windows computer and business. The user describes their business, goals, working preferences, folders, channels, and responsibilities in natural language. Nexus turns that context into one-time tasks and recurring schedules, performs permitted work using the real desktop and connected services, verifies outcomes, and delivers dated activity reports.

The user should be able to keep using Nexus while work runs in the background. A compact monitor shows the real task state and can open a live view of the desktop session, including the AI pointer and visible mouse/keyboard activity. The pointer and activity must reflect actual input events, not an animation.

Preserve the working Gemini, OpenRouter, Ollama, provider credentials, Model Studio, and chat-history functionality.

## Product principles

1. **Describe the outcome, not every click.** The user can say what they want done; Nexus plans and executes a sequence of actions.
2. **Business-aware.** A business profile stores user-provided business details, products/services, audience, brand voice, goals, channels, working hours, and operating rules. Users can discuss and revise this profile with the agent.
3. **Real work, observable.** Desktop actions use real Windows interfaces. The monitor exposes task status, live screen, AI pointer, action history, and results.
4. **Background operation.** Tasks can run while the user works elsewhere, and recurring tasks can run at configured times while the computer is awake and connected.
5. **User authority.** The user can pause, stop, or take over. Nexus must not bypass Windows security prompts, UAC, MFA, CAPTCHAs, or service permission boundaries.
6. **Truthful completion.** A task is complete only after its intended outcome is verified. Failures, partial completion, blocked steps, and missing connectivity are reported honestly.

## Product scope and phased delivery

This is a multi-subsystem product and must be delivered in independently testable phases. The long-term vision is retained; the first milestone must not pretend all integrations already exist.

### Phase 1 — Reliable local AI worker foundation

- Persistent task engine with queued, planning, running, waiting-for-approval, paused, completed, failed, cancelled, and interrupted states.
- User-selected workspace and safe file operations: list, read, search, create; later edits/deletes require separately designed safeguards.
- Native Windows desktop-control service using Windows UI Automation / Accessibility APIs first, computer vision when accessibility metadata is missing or insufficient, and real mouse/keyboard input through a dedicated controller.
- Per-task desktop session, foreground/window awareness, screenshots, structured accessibility snapshots, action verification, bounded retries, and safe stop.
- Background execution independent of the currently visible Nexus page.
- Compact always-available activity monitor with live desktop preview, AI cursor, action feed, pause/stop/take-over controls, and task status.
- Local SQLite audit trail; no provider secrets in task records or logs.

### Phase 2 — Business memory, schedules, and daily operations

- Editable business profile and task-specific operating instructions.
- One-time tasks and recurring schedules (daily, selected weekdays, intervals, and user-selected local times).
- Scheduler persists jobs and run history. It runs only while the Windows device and Nexus engine are available; missed runs are reported and handled according to an explicit catch-up policy, never silently duplicated.
- Daily summaries and date-filterable task history, including completed work, failures, pending approvals, customer activity, and deliverables.
- User-defined work hours, quiet hours, limits, and per-task permissions.

### Phase 3 — Business applications and publishing workflows

- Connector/automation adapters for services the user explicitly connects and authorizes, such as YouTube, email, supported messaging platforms, storefronts, and content tools.
- Desktop UI automation remains available for applications without a supported connector, subject to application and Windows permissions.
- Example workflows: customer follow-up and query handling; content research, scripting, editing from a user-selected footage folder, upload and publishing; comment monitoring; digital-product preparation and delivery; order/support monitoring; routine platform checks; daily reports.
- Each integration must be implemented and tested separately. Do not claim WhatsApp, YouTube, payment, or storefront operations work until the corresponding supported integration is connected and verified.

### Phase 4 — Advanced business workflows

- Multi-step agent workflows, reusable task templates, multiple specialized agents, richer reporting, and controlled handoffs.
- Expansion only after reliability, permissioning, auditability, and recovery are proven in earlier phases.

## Computer Use architecture

- **Windows Computer Use Service:** a dedicated local Windows component owns desktop sessions, enumerates windows, captures screen frames, reads UI Automation trees, and dispatches approved input.
- **Perception layer:** prefer semantic UI Automation elements and accessible names/roles/value patterns; use computer vision for visual-only controls, canvas-based apps, inaccessible controls, or cross-checking. Record which perception method supported each action.
- **Action planner:** provider-neutral structured action requests; model output is untrusted and cannot call arbitrary operating-system APIs.
- **Action executor:** strict allow-list of actions such as inspect screen, focus window, click element/coordinate, type text, key press, scroll, and wait. Validate target window, coordinates, timing, and action limits.
- **Verification:** inspect the resulting UI state after meaningful actions; do not equate a successful click call with successful task completion.
- **Live monitor:** real desktop preview plus AI pointer and actual action indicators. User interaction must not be misrepresented as AI interaction. Screen capture is local by default; sending screenshots to a cloud model requires clear provider disclosure and user settings.
- **Isolation and control:** one active controller per desktop session; explicit pause/stop; manual takeover suspends AI input; avoid hidden/background interaction with secure desktop or locked-session surfaces.

## Task, scheduling, and business context

- Task records include request, business-profile reference, provider/model, schedule/run identifiers, status, timestamps, progress, result summary, and failure details.
- Append-only events record plans, perception summaries, actions, verification, approvals, retries, and outcomes without storing secrets or unnecessary full screen contents.
- Recurring schedules create distinct run records. Each run is idempotency-keyed to prevent duplicate execution.
- On restart, running tasks become interrupted unless a safe recovery checkpoint is available. Never replay an action blindly or replay an unconsumed approval.
- Daily reports are generated from persisted task events and can be filtered by date and status.
- The user can edit, pause, resume, or delete a schedule; deletion of a schedule does not erase historical run records.

## Approval and permission model

- **Payments and purchases:** always pause and request explicit approval immediately before committing a payment, purchase, transfer, subscription, or other financial charge. Show merchant/recipient, amount, currency, purpose, and relevant details. No blanket instruction can silently authorize an unknown or changed amount/recipient.
- **Business communications:** may be sent automatically only within a user-authorized workflow, approved account, audience, content rules, and rate limits. Unclear, unusual, sensitive, or out-of-scope messages pause for review.
- **Publishing and customer actions:** may be automatic when the user has explicitly enabled the channel and workflow with defined content, account, and audience boundaries. First-time setup and material changes require confirmation.
- **Destructive or consequential actions:** deletion, irreversible changes, account/security changes, legal commitments, and actions outside configured permissions require explicit confirmation.
- **User controls:** global permissions plus per-workflow permissions; visible explanation of why an action is paused; approvals are bound to the exact action and expire if its details change.
- Nexus must never bypass authentication, MFA, CAPTCHAs, operating-system security, payment security, or platform policy controls.

## Security and privacy

- Local engine binds to loopback and uses per-launch authentication; CORS alone is not authentication.
- Windows service communicates with the engine over a narrowly scoped authenticated local interface.
- Workspace operations enforce canonical path containment, reject traversal and unsafe symlink traversal, apply size/time limits, and never overwrite on create.
- Desktop control is limited to the interactive user session and permitted windows; no stealth, credential extraction, security bypass, or unattended secure-desktop interaction.
- Secrets remain in OS-protected credential storage. Redact credentials, tokens, payment data, and private customer data from logs.
- Store screen captures only when needed for the task/audit setting; provide retention controls and avoid unnecessary capture of unrelated windows.
- External service access uses supported APIs/connectors where available and user-granted scopes. Do not scrape or automate a service in ways that violate its terms or access controls.

## Provider integration

- Keep ordinary text chat unchanged.
- Add a provider-neutral structured tool/action-call interface.
- OpenAI-compatible providers use structured tool calls; Gemini uses native function calling; Ollama support is capability-tested per selected model and server version.
- Capability checks occur before agent tasks. Unsupported models receive a clear explanation.
- Provider output is parsed only from structured response fields; never execute instructions extracted from free-form prose.
- Bound model/action rounds, task duration, token use, retries, and external calls.

## API and UI direction

Backend modules should be separated by responsibility: agent runtime, task/schedule services, business profile, tool/action registry, workspace security, Windows computer-use bridge, provider adapters, and SQLite persistence.

The UI adds:
- AI Employee home with task composer and business context.
- Task list, schedules, run history, and date filters.
- Business profile editor.
- Compact background activity monitor and expandable live desktop view.
- AI pointer and visible action feed.
- Approval inbox for payments and other configured sensitive actions.
- Daily report view.

Existing AI Command, AI Settings, Model Studio, and chat history remain available and must not regress.

## Failure handling and reliability

- Provider/network unavailable: pause or fail safely with a clear reason; do not claim completion.
- Desktop target changes or disappears: re-inspect before continuing; do not blindly reuse stale coordinates.
- UI Automation unavailable: fall back to vision only where safe and sufficiently confident; otherwise ask for help.
- User moves mouse/types during AI control: detect takeover and suspend AI input.
- App closes or Windows sleeps: persist state; report interrupted/missed work and apply the configured catch-up policy on restart.
- Duplicate schedule triggers: idempotency prevents duplicate run execution.
- Approval details change: invalidate the approval and request a new one.
- Audit persistence failure: do not claim an action/task completed when its required record cannot be saved.

## Testing and release gates

- Preserve and test existing Gemini, OpenRouter, Ollama, Model Studio, and conversation persistence behavior.
- Unit and integration tests for workspace security, task lifecycle, schedules, idempotency, approval binding, permissions, provider tool calls, and event persistence.
- Windows-specific tests for UI Automation discovery, window targeting, screen capture, pointer/input dispatch, takeover, stop behavior, and verification.
- UI tests for background monitor, live view, date filtering, daily reports, and approvals.
- End-to-end tests in a disposable Windows test environment with mock accounts and non-destructive sample tasks.
- Run backend tests, frontend lint/typecheck/build, and Windows installer workflow. The previously observed PR #2 Windows workflow failed during backend persistence tests; diagnose and fix that baseline failure before calling the installer validated.
- No release claim until the actual Windows workflow succeeds and the packaged app is tested.

## First implementation milestone

Start with Phase 1 only: preserve current provider/chat features, diagnose the known Windows persistence-test failure, deliver the persistent local task runtime and safe workspace tools, and build the Windows Computer Use Service plus live monitor in a constrained test environment. Keep browser publishing, WhatsApp/customer messaging, payments, digital-product fulfillment, and recurring business schedules as later independently tested phases. The architecture must leave clean extension points for them without presenting unavailable features as working.
