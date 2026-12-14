import unittest

from app.providers.tool_calls import normalize_openai_tool_calls, normalize_gemini_function_calls


class StructuredToolCallTests(unittest.TestCase):
    def test_normalizes_openai_tool_calls(self):
        calls = normalize_openai_tool_calls([{
            "id": "call_1",
            "type": "function",
            "function": {"name": "workspace.read_file", "arguments": "{\"path\":\"notes.txt\"}"},
        }])
        self.assertEqual(calls, [{
            "id": "call_1", "name": "workspace.read_file", "arguments": {"path": "notes.txt"}
        }])

    def test_rejects_invalid_json_arguments(self):
        with self.assertRaises(ValueError):
            normalize_openai_tool_calls([{
                "id": "call_2", "type": "function",
                "function": {"name": "workspace.read_file", "arguments": "not-json"},
            }])

    def test_rejects_non_object_arguments(self):
        with self.assertRaises(ValueError):
            normalize_openai_tool_calls([{
                "id": "call_3", "type": "function",
                "function": {"name": "workspace.read_file", "arguments": "[]"},
            }])

    def test_normalizes_gemini_function_calls(self):
        calls = normalize_gemini_function_calls([{
            "functionCall": {"name": "workspace.read_file", "args": {"path": "notes.txt"}}
        }])
        self.assertEqual(calls, [{
            "id": "gemini_0", "name": "workspace.read_file", "arguments": {"path": "notes.txt"}
        }])

    def test_rejects_unknown_gemini_part(self):
        with self.assertRaises(ValueError):
            normalize_gemini_function_calls([{"text": "not a function call"}])


if __name__ == "__main__":
    unittest.main()
