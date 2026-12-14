from __future__ import annotations

from urllib.parse import urlparse
import httpx
from .base import ProviderConfig, provider_error


def validate_base_url(value: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("Enter a valid HTTPS provider URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the provider URL. Store the API key in the secure credential field.")
    host = parsed.hostname.lower()
    loopback = host in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme != "https" and not loopback:
        raise ValueError("HTTP is allowed only for localhost providers. Use HTTPS for remote providers.")
    return value.strip().rstrip("/")


class OpenAICompatibleAdapter:
    async def list_models(self, config: ProviderConfig, secret: str | None = None) -> list[dict]:
        base = validate_base_url(config.base_url or "")
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
                response = await client.get(f"{base}/models", headers=headers)
                response.raise_for_status()
                data = response.json()
            return [{"id": item.get("id", ""), "name": item.get("name") or item.get("id", "")}
                    for item in data.get("data", []) if item.get("id")]
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("Could not reach the provider model list. Check the URL and network connection.") from exc

    async def test_connection(self, config: ProviderConfig, secret: str | None = None) -> None:
        if not config.model:
            raise RuntimeError("Select a model before testing this provider.")
        await self.generate(config, [{"role": "user", "content": "Reply with OK."}], secret)

    async def generate(self, config: ProviderConfig, messages: list[dict[str, str]], secret: str | None = None) -> str:
        if not config.model:
            raise RuntimeError("Select a model in AI Settings before sending a message.")
        base = validate_base_url(config.base_url or "")
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        try:
            async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
                response = await client.post(f"{base}/chat/completions", headers=headers, json={
                    "model": config.model, "messages": messages, "stream": False
                })
                response.raise_for_status()
                data = response.json()
            result = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if isinstance(result, list):
                result = "".join(part.get("text", "") for part in result if isinstance(part, dict))
            if not isinstance(result, str) or not result.strip():
                raise RuntimeError("The provider returned an empty response.")
            return result.strip()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("The provider request timed out. Try again or select another model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to the provider. Check its URL and network connection.") from exc


    async def generate_with_tools(self, config: ProviderConfig, messages: list[dict], tools: list[dict],
                                  secret: str | None = None) -> dict:
        """Request a structured tool turn without changing ordinary chat generation."""
        if not config.model:
            raise RuntimeError("Select a model in AI Settings before starting an agent task.")
        if not tools:
            raise ValueError("At least one registered tool is required.")
        base = validate_base_url(config.base_url or "")
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        functions = [{"type": "function", "function": item} for item in tools]
        provider_messages = []
        for message in messages:
            if message.get("role") == "tool_result":
                provider_messages.append({"role": "tool", "tool_call_id": message.get("tool_call_id"), "name": message.get("name"), "content": message.get("content", "")})
            else:
                provider_messages.append(message)
        try:
            async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
                response = await client.post(f"{base}/chat/completions", headers=headers, json={
                    "model": config.model, "messages": provider_messages, "tools": functions,
                    "tool_choice": "auto", "stream": False,
                })
                response.raise_for_status()
                data = response.json()
            message = data.get("choices", [{}])[0].get("message", {})
            from .tool_calls import normalize_openai_tool_calls
            calls = normalize_openai_tool_calls(message.get("tool_calls", []))
            content = message.get("content") or ""
            if isinstance(content, list):
                content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
            if not isinstance(content, str):
                raise RuntimeError("The provider returned an unsupported response format.")
            if not calls and not content.strip():
                raise RuntimeError("The provider returned neither a message nor a tool call.")
            return {"content": content.strip(), "tool_calls": calls}
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(provider_error(exc.response.status_code)) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("The provider request timed out. Try again or select another model.") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Could not connect to the provider. Check its URL and network connection.") from exc
