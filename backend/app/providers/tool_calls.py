import json
from typing import Any


def _arguments(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("The AI provider returned invalid tool arguments.") from exc
    if not isinstance(value, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    return value


def normalize_openai_tool_calls(raw_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for index, call in enumerate(raw_calls):
        function = call.get("function") or {}
        name = function.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("The AI provider returned a tool call without a name.")
        normalized.append({
            "id": str(call.get("id") or f"openai_{index}"),
            "name": name,
            "arguments": _arguments(function.get("arguments", {})),
        })
    return normalized


def normalize_gemini_function_calls(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for index, part in enumerate(parts):
        function = part.get("functionCall")
        if not isinstance(function, dict):
            continue
        name = function.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Gemini returned a function call without a name.")
        normalized.append({
            "id": f"gemini_{index}",
            "name": name,
            "arguments": _arguments(function.get("args", {})),
        })
    if not normalized and parts:
        raise ValueError("Gemini response did not contain a supported function call.")
    return normalized
