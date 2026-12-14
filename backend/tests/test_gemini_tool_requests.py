import asyncio
import json
import unittest
from unittest.mock import patch
import httpx

from app.providers.base import ProviderConfig
from app.providers.gemini import GeminiAdapter


class GeminiToolRequestTests(unittest.TestCase):
    def test_sends_function_declarations_and_normalizes_call(self):
        seen = {}
        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [
                {"functionCall": {"name": "workspace.read_file", "args": {"path": "brief.txt"}}}
            ]}}]})
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)

        async def run():
            adapter = GeminiAdapter()
            config = ProviderConfig("gemini", "gemini", "Gemini", model="gemini-test")
            tools = [{"name": "workspace.read_file", "description": "Read a file",
                      "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                                     "required": ["path"]}}]
            with patch("app.providers.gemini.httpx.AsyncClient", side_effect=factory):
                result = await adapter.generate_with_tools(
                    config, [{"role": "user", "content": "Read brief.txt"}], tools, "secret"
                )
            self.assertEqual(result["tool_calls"][0]["arguments"], {"path": "brief.txt"})
        asyncio.run(run())
        self.assertEqual(seen["body"]["tools"][0]["functionDeclarations"][0]["name"], "workspace.read_file")
        self.assertEqual(seen["body"]["toolConfig"]["functionCallingConfig"]["mode"], "AUTO")
        self.assertEqual(seen["body"]["tools"][0]["functionDeclarations"][0]["parameters"]["type"], "OBJECT")
        self.assertEqual(seen["body"]["tools"][0]["functionDeclarations"][0]["parameters"]["properties"]["path"]["type"], "STRING")


if __name__ == "__main__":
    unittest.main()
