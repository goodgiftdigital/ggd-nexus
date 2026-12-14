import os
import tempfile
import unittest
from unittest.mock import patch


class AgentTaskStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.temp.name, "agent-test.db")
        patcher = patch.dict(os.environ, {"NEXUS_DB_PATH": self.db})
        patcher.start()
        self.addCleanup(patcher.stop)
        from app import storage
        storage.engine.dispose()
        storage.DB_PATH = self.db
        storage.engine = storage.create_engine(f"sqlite:///{self.db}", connect_args={"check_same_thread": False})
        self.storage = storage
        storage.init_db()

    def tearDown(self):
        self.storage.engine.dispose()
        self.temp.cleanup()

    def test_task_and_events_survive_storage_reinitialization(self):
        task = self.storage.create_agent_task("Organize my notes", "gemini", "gemini-2.5-flash")
        task_id = task["id"]
        self.storage.append_task_event(task_id, "task.started", "Task accepted")
        self.storage.update_agent_task(task_id, status="running")
        self.storage.engine.dispose()
        self.storage.engine = self.storage.create_engine(
            f"sqlite:///{self.db}", connect_args={"check_same_thread": False}
        )
        self.storage.init_db()

        restored = self.storage.get_agent_task(task_id)
        events = self.storage.list_task_events(task_id)
        self.assertEqual(restored["status"], "running")
        self.assertEqual(restored["prompt"], "Organize my notes")
        self.assertEqual([event["event_type"] for event in events], ["task.created", "task.started"])


    def test_approval_is_bound_to_task_and_can_only_be_consumed_once(self):
        task = self.storage.create_agent_task("Create a draft", "gemini", "gemini-2.5-flash")
        approval = self.storage.create_task_approval(
            task["id"], "workspace.create_file", '{"path":"draft.txt","content":"hello"}'
        )
        decided = self.storage.decide_task_approval(task["id"], approval["id"], True)
        self.assertEqual(decided["status"], "approved")
        self.assertTrue(self.storage.consume_task_approval(task["id"], approval["id"]))
        self.assertFalse(self.storage.consume_task_approval(task["id"], approval["id"]))
        with self.assertRaises(ValueError):
            self.storage.decide_task_approval(task["id"], approval["id"], True)

    def test_interrupted_tasks_are_marked_and_pending_approvals_are_not_replayed(self):
        task = self.storage.create_agent_task("Continue later", "ollama", "llama3")
        self.storage.update_agent_task(task["id"], status="running")
        self.storage.recover_interrupted_agent_tasks()
        restored = self.storage.get_agent_task(task["id"])
        self.assertEqual(restored["status"], "interrupted")
        self.assertEqual(self.storage.list_pending_task_approvals(task["id"]), [])


if __name__ == "__main__":
    unittest.main()
