import asyncio
import unittest

from app.agents.executor import AgentExecutor
from app.tools.registry import ToolRegistry


class FakeAdapter:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def generate_with_tools(self, config, messages, tools, secret=None):
        self.requests.append({"messages": messages, "tools": tools})
        return self.responses.pop(0)


class AgentExecutorTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.registry.register(
            "workspace.read_file",
            {"type": "object", "description": "Read a file",
             "properties": {"path": {"type": "string"}}, "required": ["path"]},
            lambda args: {"content": "hello from file"},
        )
        self.registry.register(
            "workspace.create_file",
            {"type": "object", "description": "Create a file",
             "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
             "required": ["path", "content"]},
            lambda args: {"created": True},
            permission="approval",
        )

    def test_executes_registered_read_tool_and_returns_final_answer(self):
        adapter = FakeAdapter([
            {"content": "", "tool_calls": [{"id": "c1", "name": "workspace.read_file",
                                             "arguments": {"path": "brief.txt"}}]},
            {"content": "The file says hello from file.", "tool_calls": []},
        ])
        async def run():
            result = await AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Read brief.txt"}]
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["content"], "The file says hello from file.")
            self.assertEqual(len(adapter.requests), 2)
        asyncio.run(run())

    def test_pauses_for_approval_instead_of_executing_write(self):
        adapter = FakeAdapter([{"content": "", "tool_calls": [{
            "id": "c2", "name": "workspace.create_file",
            "arguments": {"path": "new.txt", "content": "draft"}
        }]}])
        async def run():
            result = await AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Create a file"}]
            )
            self.assertEqual(result["status"], "waiting_approval")
            self.assertTrue(result["approval"]["approval_required"])
            self.assertEqual(len(adapter.requests), 1)
        asyncio.run(run())


    def test_approved_action_executes_only_when_exact_arguments_match(self):
        adapter = FakeAdapter([
            {"content": "", "tool_calls": [{"id": "c4", "name": "workspace.create_file",
             "arguments": {"path": "new.txt", "content": "draft"}}]},
            {"content": "Created the draft.", "tool_calls": []},
        ])
        async def run():
            result = await AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Create a file"}],
                approved_action={"tool_name": "workspace.create_file",
                                 "arguments": {"path": "new.txt", "content": "draft"}}
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["content"], "Created the draft.")

        asyncio.run(run())

    def test_changed_arguments_still_require_approval(self):
        adapter = FakeAdapter([{"content": "", "tool_calls": [{
            "id": "c5", "name": "workspace.create_file",
            "arguments": {"path": "other.txt", "content": "changed"}
        }]}])
        async def run():
            result = await AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Create a file"}],
                approved_action={"tool_name": "workspace.create_file",
                                 "arguments": {"path": "new.txt", "content": "draft"}}
            )
            self.assertEqual(result["status"], "waiting_approval")

        asyncio.run(run())


    def test_pause_event_blocks_tool_execution_until_resumed(self):
        executed = []
        self.registry.register(
            "workspace.mark",
            {"type": "object", "description": "Mark a step", "properties": {}, "required": []},
            lambda args: executed.append(True) or {"ok": True},
        )
        async def run():
            pause_event = asyncio.Event()
            pause_event.set()
            class PausingAdapter(FakeAdapter):
                async def generate_with_tools(inner, config, messages, tools, secret=None):
                    response = await super(PausingAdapter, inner).generate_with_tools(config, messages, tools, secret)
                    if len(inner.requests) == 1:
                        pause_event.clear()
                    return response
            adapter = PausingAdapter([
                {"content": "", "tool_calls": [{"id": "pause-1", "name": "workspace.mark", "arguments": {}}]},
                {"content": "Finished after resume.", "tool_calls": []},
            ])
            worker = asyncio.create_task(AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Do the step"}], pause_event=pause_event
            ))
            await asyncio.sleep(0.02)
            self.assertEqual(executed, [])
            pause_event.set()
            result = await worker
            self.assertEqual(result["status"], "completed")
            self.assertEqual(executed, [True])
        asyncio.run(run())

    def test_rejects_unknown_tools_without_execution(self):
        adapter = FakeAdapter([{"content": "", "tool_calls": [{
            "id": "c3", "name": "system.run_shell", "arguments": {"command": "whoami"}
        }]}])
        async def run():
            result = await AgentExecutor(self.registry).run(
                adapter, object(), [{"role": "user", "content": "Run a command"}]
            )
            self.assertEqual(result["status"], "failed")
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
