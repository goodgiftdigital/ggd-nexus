import unittest

from app.tools.registry import ToolRegistry
from app.tools.computer_use import register_computer_use_tools


class FakeComputerSession:
    def inspect(self):
        return {
            "active_window": {"title": "Notepad"},
            "elements": [{"name": "Text Editor"}],
            "pointer": {"x": 10, "y": 20},
            "perception": "test",
            "screen": {"image_base64": "must-not-be-sent-to-model"},
        }

    def execute(self, action):
        return {"executed": action}


class ComputerUseToolTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.session = FakeComputerSession()
        register_computer_use_tools(self.registry, self.session)

    def test_inspect_tool_returns_accessibility_without_screenshot_bytes(self):
        result = self.registry.execute("computer.inspect", {})
        self.assertEqual(result["active_window"]["title"], "Notepad")
        self.assertNotIn("screen", result)

    def test_input_tool_requires_approval(self):
        result = self.registry.execute("computer.type_text", {"text": "Hello"})
        self.assertTrue(result["approval_required"])
        self.assertEqual(result["tool_name"], "computer.type_text")

    def test_approved_input_tool_runs_exact_arguments(self):
        result = self.registry.execute(
            "computer.type_text", {"text": "Hello"}, {"approved": True}
        )
        self.assertEqual(result["executed"], {"type": "type_text", "text": "Hello"})


if __name__ == "__main__":
    unittest.main()
