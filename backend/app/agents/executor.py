import json
from typing import Any

from app.tools.registry import ToolRegistry


class AgentExecutor:
    """Bounded tool loop: only registered tools can run; approval tools pause the task."""

    def __init__(self, registry: ToolRegistry, max_tool_rounds: int = 5):
        self.registry = registry
        self.max_tool_rounds = max(1, min(int(max_tool_rounds), 8))

    async def run(self, adapter: Any, config: Any, messages: list[dict], secret: str | None = None, approved_action: dict | None = None, event_callback: Any = None, pause_event: Any = None) -> dict:
        working = [dict(message) for message in messages]
        schemas = self.registry.schemas()
        for _round in range(self.max_tool_rounds):
            if pause_event is not None:
                await pause_event.wait()
            response = await adapter.generate_with_tools(config, working, schemas, secret)
            if pause_event is not None:
                await pause_event.wait()
            content = response.get("content", "")
            calls = response.get("tool_calls", [])
            if not calls:
                if not isinstance(content, str) or not content.strip():
                    return {"status": "failed", "error": "The AI returned an empty final response."}
                return {"status": "completed", "content": content.strip(), "tool_rounds": _round}
            assistant_calls = []
            for call in calls:
                assistant_calls.append({
                    "id": call.get("id") or "tool_call",
                    "type": "function",
                    "function": {
                        "name": call.get("name"),
                        "arguments": json.dumps(call.get("arguments", {}), ensure_ascii=False),
                    },
                })
            working.append({"role": "assistant", "content": content or "", "tool_calls": assistant_calls})
            for call in calls:
                if pause_event is not None:
                    await pause_event.wait()
                name = call.get("name")
                arguments = call.get("arguments")
                try:
                    approved = bool(approved_action and approved_action.get('tool_name') == name and approved_action.get('arguments') == arguments)
                    if event_callback:
                        event_callback('tool.started', name)
                    result = self.registry.execute(name, arguments, {'approved': approved})
                    if approved:
                        approved_action = None
                    if event_callback:
                        event_callback('tool.completed' if not result.get('approval_required') else 'tool.approval_required', name)
                except (KeyError, ValueError, TypeError) as exc:
                    return {"status": "failed", "error": f"AI requested an invalid or unavailable tool: {exc}"}
                if result.get("approval_required"):
                    return {
                        "status": "waiting_approval",
                        "content": content,
                        "approval": result,
                        "tool_rounds": _round + 1,
                    }
                working.append({
                    "role": "tool_result",
                    "name": name,
                    "tool_call_id": call.get("id") or "tool_call",
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                })
        return {"status": "failed", "error": "The task reached the maximum number of tool rounds.", "tool_rounds": self.max_tool_rounds}
