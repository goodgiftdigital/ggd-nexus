import asyncio
import json
import unittest
from unittest.mock import patch
import httpx

from app.providers.base import ProviderConfig
from app.providers.gemini import GeminiAdapter


class GeminiToolRequestTests(unittest.TestCase):

    def test_formats_function_call_and_function_response_turns(self):
        seen = {}
        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Done."}]}}]})
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)
        async def run():
            adapter = GeminiAdapter()
            config = ProviderConfig("gemini", "gemini", "Gemini", model="gemini-test")
            messages = [
                {"role": "user", "content": "Read a file"},
                {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "gemini_0", "type": "function",
                    "function": {"name": "workspace.read_file", "arguments": json.dumps({"path": "brief.txt"})}
                }]},
                {"role": "tool_result", "name": "workspace.read_file", "tool_call_id": "gemini_0",
                 "content": json.dumps({"content": "hello"})},
            ]
            with patch("app.providers.gemini.httpx.AsyncClient", side_effect=factory):
                result = await adapter.generate_with_tools(config, messages, [
                    {"name": "workspace.read_file", "description": "Read", "parameters": {"type": "object", "properties": {}}}
                ], "secret")
            self.assertEqual(result["content"], "Done.")
        asyncio.run(run())
        model_parts = seen["body"]["contents"][1]["parts"]
        response_parts = seen["body"]["contents"][2]["parts"]
        self.assertEqual(model_parts[0]["functionCall"]["name"], "workspace.read_file")
        self.assertEqual(model_parts[0]["functionCall"]["args"], {"path": "brief.txt"})
        self.assertEqual(response_parts[0]["functionResponse"]["name"], "workspace.read_file")
        self.assertEqual(response_parts[0]["functionResponse"]["response"]["result"]["content"], "hello")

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
