import tempfile
import unittest
from pathlib import Path

from app.tools.registry import ToolRegistry
from app.tools.workspace import register_workspace_tools
from app.workspace import WorkspaceService


class ToolRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = WorkspaceService(self.root)
        (self.root / "brief.txt").write_text("Local business launch plan", encoding="utf-8")
        self.registry = ToolRegistry()
        register_workspace_tools(self.registry, self.workspace)

    def tearDown(self):
        self.temp.cleanup()

    def test_executes_registered_read_tool_and_returns_result(self):
        result = self.registry.execute("workspace.read_file", {"path": "brief.txt"})
        self.assertEqual(result["content"], "Local business launch plan")

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(KeyError):
            self.registry.execute("system.run_shell", {"command": "whoami"})

    def test_invalid_arguments_are_rejected_before_handler(self):
        with self.assertRaises(ValueError):
            self.registry.execute("workspace.read_file", {"path": "../outside.txt"})

    def test_create_file_is_not_executed_without_approval(self):
        result = self.registry.execute("workspace.create_file", {"path": "new.txt", "content": "draft"})
        self.assertTrue(result["approval_required"])
        self.assertFalse((self.root / "new.txt").exists())

    def test_create_file_executes_only_with_explicit_approval_context(self):
        result = self.registry.execute(
            "workspace.create_file",
            {"path": "new.txt", "content": "draft"},
            context={"approved": True},
        )
        self.assertTrue(result["created"])
        self.assertEqual((self.root / "new.txt").read_text(encoding="utf-8"), "draft")


if __name__ == "__main__":
    unittest.main()
