from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    permission: str = "read"


class ToolRegistry:
    """Allow-list for bounded tools exposed to the AI runtime."""

    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, name: str, schema: dict[str, Any], handler: Callable, permission: str = "read"):
        if not name or name in self._tools:
            raise ValueError("Tool names must be non-empty and unique.")
        if permission not in {"read", "approval"}:
            raise ValueError("Unsupported tool permission.")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ValueError("Tool arguments must use an object schema.")
        self._tools[name] = ToolDefinition(name, schema, handler, permission)

    def get(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError("Unknown tool.")
        return self._tools[name]

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {"name": item.name, "description": item.schema.get("description", ""),
             "parameters": {key: value for key, value in item.schema.items() if key != "description"}}
            for item in self._tools.values()
        ]

    def execute(self, name: str, arguments: dict[str, Any], context: dict[str, Any] | None = None):
        tool = self.get(name)
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object.")
        properties = tool.schema.get("properties", {})
        required = tool.schema.get("required", [])
        if set(arguments) - set(properties) or any(key not in arguments for key in required):
            raise ValueError("Tool arguments do not match the registered schema.")
        for key, value in arguments.items():
            expected = properties[key].get("type")
            if expected == "string" and not isinstance(value, str):
                raise ValueError(f"'{key}' must be text.")
            if expected == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
                raise ValueError(f"'{key}' must be an integer.")
        if tool.permission == "approval" and not (context or {}).get("approved", False):
            return {"approval_required": True, "tool_name": name, "arguments": arguments}
        return tool.handler(arguments)
