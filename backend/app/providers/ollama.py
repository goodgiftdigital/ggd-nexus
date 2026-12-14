from __future__ import annotations

import httpx
from .base import ProviderConfig, provider_error


class OllamaAdapter:
    async def list_models(self, config: ProviderConfig, secret: str | None = None) -> list[dict]:
        base = (config.base_url or "http://127.0.0.1:11434").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(f"{base}/api/tags")
                response.raise_for_status()
                data = response.json()
            return [{"id": item.get("name", ""), "name": item.get("name", ""),
                     "size": item.get("size"), "digest": item.get("digest")}
                    for item in data.get("models", []) if item.get("name")]
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("Ollama is offline or its model list could not be read. Start Ollama and refresh.") from exc

    async def test_connection(self, config: ProviderConfig, secret: str | None = None) -> None:
        models = await self.list_models(config)
        if not config.model or config.model not in {item["id"] for item in models}:
            raise RuntimeError("Select an installed Ollama model before testing this provider.")

    async def generate(self, config: ProviderConfig, messages: list[dict[str, str]], secret: str | None = None) -> str:
        if not config.model:
            raise RuntimeError("Select an installed Ollama model in AI Settings.")
        base = (config.base_url or "http://127.0.0.1:11434").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.post(f"{base}/api/chat", json={
                    "model": config.model, "messages": messages, "stream": False
                })
                response.raise_for_status()
                data = response.json()
            content = data.get("message", {}).get("content", "").strip()
            if not content:
                raise RuntimeError("Ollama returned an empty response.")
            return content
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("Ollama took too long to respond. Try again or use a smaller model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to Ollama. Confirm that the local service is running.") from exc


    async def generate_with_tools(self, config: ProviderConfig, messages: list[dict], tools: list[dict],
                                  secret: str | None = None) -> dict:
        """Request Ollama tool calls; unsupported models return a clear provider error."""
        if not config.model:
            raise RuntimeError("Select an installed Ollama model in AI Settings.")
        if not tools:
            raise ValueError("At least one registered tool is required.")
        base = (config.base_url or "http://127.0.0.1:11434").rstrip("/")
        declarations = [{"type": "function", "function": item} for item in tools]
        provider_messages = []
        for message in messages:
            if message.get("role") == "tool_result":
                provider_messages.append({"role": "tool", "tool_name": message.get("name"), "content": message.get("content", "")})
            else:
                provider_messages.append(message)
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.post(f"{base}/api/chat", json={
                    "model": config.model, "messages": provider_messages, "tools": declarations, "stream": False
                })
                response.raise_for_status()
                data = response.json()
            message = data.get("message", {})
            raw_calls = message.get("tool_calls", [])
            from .tool_calls import normalize_openai_tool_calls
            calls = normalize_openai_tool_calls(raw_calls)
            content = message.get("content") or ""
            if not isinstance(content, str):
                raise RuntimeError("Ollama returned an unsupported response format.")
            if not calls and not content.strip():
                raise RuntimeError("Ollama returned neither a message nor a tool call. This model may not support tools.")
            return {"content": content.strip(), "tool_calls": calls}
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {400, 404, 422}:
                raise RuntimeError("This Ollama model or version may not support tool calling. Try a tool-capable model and update Ollama.") from exc
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("Ollama took too long to respond. Try again or use a smaller model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to Ollama. Confirm that the local service is running.") from exc
