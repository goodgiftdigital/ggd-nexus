from __future__ import annotations

import asyncio
import json
import logging
from typing import Callable

from app.agents.executor import AgentExecutor
from app.chat import _ADAPTERS, _secret
from app.provider_config import get_config
from app.storage import append_task_event, create_task_approval, get_agent_task, update_agent_task, claim_due_agent_schedules, get_business_profile
from app.tools.registry import ToolRegistry
from app.tools.workspace import register_workspace_tools
from app.tools.computer_use import register_computer_use_tools

logger = logging.getLogger(__name__)


class AgentTaskRuntime:
    """In-process bounded worker backed by persistent SQLite task and event records."""

    def __init__(self, workspace_factory: Callable, computer_session=None):
        self.workspace_factory = workspace_factory
        self.computer_session = computer_session
        self._workers: dict[str, asyncio.Task] = {}
        self._pause_events: dict[str, asyncio.Event] = {}
        self._scheduler: asyncio.Task | None = None

    def start_scheduler(self) -> None:
        if self._scheduler is None or self._scheduler.done():
            self._scheduler = asyncio.create_task(self._schedule_loop())

    async def _schedule_loop(self) -> None:
        while True:
            try:
                for task in claim_due_agent_schedules():
                    self.start(task["id"])
            except Exception:
                logger.exception("Scheduled task polling failed; it will retry.")
            await asyncio.sleep(10)

    def start(self, task_id: str) -> None:
        existing = self._workers.get(task_id)
        if existing and not existing.done():
            return
        pause_event = asyncio.Event()
        pause_event.set()
        self._pause_events[task_id] = pause_event
        self._workers[task_id] = asyncio.create_task(self._run(task_id))

    async def resume(self, task_id: str, approval: dict) -> None:
        task = get_agent_task(task_id)
        if not task:
            raise KeyError("Task not found.")
        if task["status"] != "waiting_approval":
            raise ValueError("This task is no longer waiting for approval.")
        action = {"tool_name": approval["tool_name"], "arguments": json.loads(approval["arguments_json"])}
        pause_event = self._pause_events.setdefault(task_id, asyncio.Event())
        pause_event.set()
        update_agent_task(task_id, status="queued", error="")
        append_task_event(task_id, "task.resumed", "Approved action is being resumed.")
        self._workers[task_id] = asyncio.create_task(self._run(task_id, action))

    async def pause(self, task_id: str) -> None:
        task = get_agent_task(task_id)
        if not task:
            raise KeyError("Task not found.")
        if task["status"] != "running" or task_id not in self._pause_events:
            raise ValueError("Only a running task can be paused.")
        self._pause_events[task_id].clear()
        update_agent_task(task_id, status="paused")
        append_task_event(task_id, "task.paused", "Task paused by the user.")

    async def resume_task(self, task_id: str) -> None:
        task = get_agent_task(task_id)
        if not task:
            raise KeyError("Task not found.")
        if task["status"] != "paused" or task_id not in self._pause_events:
            raise ValueError("This task is not paused.")
        self._pause_events[task_id].set()
        update_agent_task(task_id, status="running")
        append_task_event(task_id, "task.resumed", "Task resumed by the user.")

    async def cancel(self, task_id: str) -> None:
        task = get_agent_task(task_id)
        if not task:
            raise KeyError("Task not found.")
        pause_event = self._pause_events.get(task_id)
        if pause_event:
            pause_event.set()
        worker = self._workers.get(task_id)
        if worker and not worker.done():
            worker.cancel()
        update_agent_task(task_id, status="cancelled", error="Cancelled by the user.")
        append_task_event(task_id, "task.cancelled", "Task cancelled by the user.")

    async def _run(self, task_id: str, approved_action: dict | None = None) -> None:
        task = get_agent_task(task_id)
        if not task:
            return
        try:
            update_agent_task(task_id, status="running", error="")
            append_task_event(task_id, "task.started", "AI employee started working.")
            provider_id = task["provider"]
            if provider_id == "auto":
                for candidate in ("gemini", "openrouter", "ollama"):
                    try:
                        candidate_config = get_config(candidate)
                        if candidate_config.enabled and (candidate_config.type == "ollama" and candidate_config.model or candidate_config.type != "ollama" and _secret(candidate)):
                            provider_id = candidate
                            break
                    except Exception:
                        continue
                else:
                    raise RuntimeError("No configured AI provider is ready for agent tasks.")
            config = get_config(provider_id)
            if not config.enabled:
                raise RuntimeError("The selected AI provider is disabled.")
            if task.get("model"):
                config.model = task["model"]
            secret = _secret(provider_id)
            if config.type != "ollama" and not secret:
                raise RuntimeError(f"{config.name} has no saved API credential.")
            registry = ToolRegistry()
            register_workspace_tools(registry, self.workspace_factory())
            if self.computer_session is not None and self.computer_session.get_state().get("status") == "running":
                register_computer_use_tools(registry, self.computer_session)
            profile = get_business_profile()
            profile_fields = ("business_name", "description", "products_services", "target_audience", "brand_voice", "goals", "channels", "working_preferences")
            profile_context = "\n".join(f"{field.replace('_', ' ').title()}: {profile[field]}" for field in profile_fields if profile.get(field))
            task_message = ("Business profile context (use only where relevant):\n" + profile_context + "\n\nUser task: " + task["prompt"]) if profile_context else task["prompt"]
            result = await AgentExecutor(registry, max_tool_rounds=5).run(
                _ADAPTERS[config.type], config,
                [{"role": "user", "content": task_message}],
                secret, approved_action=approved_action,
                event_callback=lambda event_type, tool_name: append_task_event(task_id, event_type, f'{tool_name}'),
                pause_event=self._pause_events.setdefault(task_id, asyncio.Event()),
            )
            if result["status"] == "waiting_approval":
                approval = result["approval"]
                saved = create_task_approval(
                    task_id, approval["tool_name"],
                    json.dumps(approval["arguments"], ensure_ascii=False, sort_keys=True),
                )
                update_agent_task(task_id, status="waiting_approval")
                append_task_event(task_id, "task.waiting_approval", f"Waiting for approval: {saved['tool_name']}.")
            elif result["status"] == "completed":
                update_agent_task(task_id, status="completed", result=result["content"])
                append_task_event(task_id, "task.completed", "Task completed with a final response.")
            else:
                update_agent_task(task_id, status="failed", error=result.get("error", "Task failed."))
                append_task_event(task_id, "task.failed", result.get("error", "Task failed."))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            try:
                update_agent_task(task_id, status="failed", error=str(exc)[:1000])
                append_task_event(task_id, "task.failed", str(exc)[:1000])
            except Exception:
                pass
        finally:
            if self._workers.get(task_id) is asyncio.current_task():
                self._workers.pop(task_id, None)
                self._pause_events.pop(task_id, None)

    async def shutdown(self) -> None:
        if self._scheduler and not self._scheduler.done():
            self._scheduler.cancel()
            await asyncio.gather(self._scheduler, return_exceptions=True)
        workers = list(self._workers.values())
        for worker in workers:
            worker.cancel()
        if workers:
            await asyncio.gather(*workers, return_exceptions=True)
