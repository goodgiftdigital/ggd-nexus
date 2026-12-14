import asyncio
import json
import unittest
from unittest.mock import patch
import httpx

from app.providers.base import ProviderConfig
from app.providers.openai_compatible import OpenAICompatibleAdapter


class OpenAIToolRequestTests(unittest.TestCase):
    def test_sends_registered_tools_and_normalizes_model_tool_call(self):
        seen = {}
        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"choices": [{"message": {
                "content": None,
                "tool_calls": [{"id": "call_1", "type": "function", "function": {
                    "name": "workspace.read_file", "arguments": "{\"path\":\"brief.txt\"}"
                }}]
            }}]})
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)

        async def run():
            adapter = OpenAICompatibleAdapter()
            config = ProviderConfig("openrouter", "openai", "OpenRouter",
                                    base_url="https://openrouter.ai/api/v1", model="test/model")
            tools = [{"name": "workspace.read_file", "description": "Read a file",
                      "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                                     "required": ["path"]}}]
            with patch("app.providers.openai_compatible.httpx.AsyncClient", side_effect=factory):
                result = await adapter.generate_with_tools(
                    config, [{"role": "user", "content": "Read brief.txt"}], tools, "secret"
                )
            self.assertEqual(result["tool_calls"][0]["arguments"], {"path": "brief.txt"})
        asyncio.run(run())
        self.assertEqual(seen["body"]["tools"][0]["function"]["name"], "workspace.read_file")
        self.assertEqual(seen["body"]["tool_choice"], "auto")


if __name__ == "__main__":
    unittest.main()
