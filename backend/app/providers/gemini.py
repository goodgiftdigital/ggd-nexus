from __future__ import annotations

import httpx
import json
from .base import ProviderConfig, provider_error


class GeminiAdapter:
    async def list_models(self, config: ProviderConfig, secret: str | None = None) -> list[dict]:
        if not secret:
            raise RuntimeError("Add a Gemini API key in AI Settings.")
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
                response = await client.get("https://generativelanguage.googleapis.com/v1beta/models",
                                            headers={"x-goog-api-key": secret})
                response.raise_for_status()
                data = response.json()
            return [{"id": item["name"].removeprefix("models/"),
                     "name": item.get("displayName") or item["name"].removeprefix("models/")}
                    for item in data.get("models", []) if "generateContent" in item.get("supportedGenerationMethods", [])]
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("Could not reach Gemini. Check the API key and network connection.") from exc

    async def test_connection(self, config: ProviderConfig, secret: str | None = None) -> None:
        if not secret:
            raise RuntimeError("Add a Gemini API key in AI Settings.")
        if not config.model:
            raise RuntimeError("Select a Gemini model before testing this provider.")
        await self.generate(config, [{"role": "user", "content": "Reply with OK."}], secret)

    async def generate(self, config: ProviderConfig, messages: list[dict[str, str]], secret: str | None = None) -> str:
        if not secret:
            raise RuntimeError("Add a Gemini API key in AI Settings.")
        model = config.model or "gemini-2.5-flash"
        contents = []
        for message in messages:
            role = "model" if message["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message["content"]}]})
        try:
            async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": secret},
                    json={"contents": contents, "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048}})
                response.raise_for_status()
                data = response.json()
            candidates = data.get("candidates", [])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            result = "\n".join(part.get("text", "") for part in parts).strip()
            if not result:
                raise RuntimeError("Gemini returned no text. Check the selected model and API key.")
            return result
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("Gemini request timed out. Try again or select another model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to Gemini. Check your network connection.") from exc


    async def generate_with_tools(self, config: ProviderConfig, messages: list[dict], tools: list[dict],
                                  secret: str | None = None) -> dict:
        """Use Gemini function calling while keeping the normal chat path unchanged."""
        if not secret:
            raise RuntimeError("Add a Gemini API key in AI Settings.")
        if not tools:
            raise ValueError("At least one registered tool is required.")
        model = config.model or "gemini-2.5-flash"
        contents = []
        for message in messages:
            message_role = message.get("role")
            if message_role == "tool_result":
                try:
                    tool_result = json.loads(message.get("content", "{}"))
                except (TypeError, ValueError) as exc:
                    raise RuntimeError("The local tool returned an invalid result.") from exc
                contents.append({"role": "user", "parts": [{
                    "functionResponse": {"name": message.get("name"), "response": {"result": tool_result}}
                }]})
            elif message_role == "assistant" and message.get("tool_calls"):
                parts = []
                if message.get("content"):
                    parts.append({"text": message["content"]})
                for call in message["tool_calls"]:
                    function = call.get("function", {})
                    try:
                        arguments = json.loads(function.get("arguments", "{}"))
                    except (TypeError, ValueError) as exc:
                        raise RuntimeError("The AI returned invalid function arguments.") from exc
                    parts.append({"functionCall": {"name": function.get("name"), "args": arguments}})
                contents.append({"role": "model", "parts": parts})
            else:
                role = "model" if message_role in {"assistant", "model"} else "user"
                contents.append({"role": role, "parts": [{"text": message.get("content", "")}]})
        def to_gemini_schema(schema: dict) -> dict:
            converted = {}
            for key, value in schema.items():
                if key == "type" and isinstance(value, str):
                    converted[key] = value.upper()
                elif key == "properties" and isinstance(value, dict):
                    converted[key] = {name: to_gemini_schema(prop) for name, prop in value.items()}
                elif key == "items" and isinstance(value, dict):
                    converted[key] = to_gemini_schema(value)
                elif key in {"description", "required", "enum", "format", "nullable"}:
                    converted[key] = value
            return converted

        declarations = [{"name": item["name"], "description": item.get("description", ""),
                         "parameters": to_gemini_schema(item.get("parameters", {"type": "object", "properties": {}}))}
                        for item in tools]
        try:
            async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": secret},
                    json={"contents": contents, "tools": [{"functionDeclarations": declarations}],
                          "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
                          "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048}},
                )
                response.raise_for_status()
                data = response.json()
            candidates = data.get("candidates", [])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            from .tool_calls import normalize_gemini_function_calls
            calls = normalize_gemini_function_calls([part for part in parts if "functionCall" in part])
            content = "\\n".join(part.get("text", "") for part in parts if isinstance(part.get("text"), str)).strip()
            if not calls and not content:
                raise RuntimeError("Gemini returned neither a message nor a function call.")
            return {"content": content, "tool_calls": calls}
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("Gemini request timed out. Try again or select another model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to Gemini. Check your network connection.") from exc
