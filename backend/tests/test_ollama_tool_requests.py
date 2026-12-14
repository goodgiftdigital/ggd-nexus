import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from app.providers.base import ProviderConfig
from app.providers.ollama import OllamaAdapter


class OllamaToolRequestTests(unittest.TestCase):
    def test_formats_tool_results_and_normalizes_calls(self):
        seen = {}
        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"message": {"content": "Done.", "tool_calls": []}})
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)

        async def run():
            adapter = OllamaAdapter()
            config = ProviderConfig("ollama", "ollama", "Ollama", base_url="http://127.0.0.1:11434", model="llama3.2")
            messages = [
                {"role": "user", "content": "Read a file"},
                {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "c1", "type": "function",
                    "function": {"name": "workspace.read_file", "arguments": json.dumps({"path": "brief.txt"})}
                }]},
                {"role": "tool_result", "name": "workspace.read_file", "tool_call_id": "c1",
                 "content": json.dumps({"content": "hello"})},
            ]
            with patch("app.providers.ollama.httpx.AsyncClient", side_effect=factory):
                result = await adapter.generate_with_tools(
                    config, messages,
                    [{"name": "workspace.read_file", "description": "Read", "parameters": {"type": "object", "properties": {}}}],
                )
            self.assertEqual(result["content"], "Done.")
        asyncio.run(run())
        self.assertEqual(seen["body"]["messages"][2]["role"], "tool")
        self.assertEqual(seen["body"]["messages"][2]["tool_name"], "workspace.read_file")
        self.assertEqual(json.loads(seen["body"]["messages"][2]["content"]), {"content": "hello"})


if __name__ == "__main__":
    unittest.main()
