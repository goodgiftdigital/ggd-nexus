import unittest
from unittest.mock import patch

from app.computer_use import ComputerUseError, ComputerUseSession


class ComputerUseContractTests(unittest.TestCase):
    def test_non_windows_platform_is_explicitly_unsupported(self):
        session = ComputerUseSession()
        with patch("app.computer_use.session.platform.system", return_value="Linux"):
            with self.assertRaisesRegex(ComputerUseError, "Windows desktop app"):
                session.start()

    def test_session_pause_resume_takeover_and_stop_states(self):
        session = ComputerUseSession()
        with patch("app.computer_use.session.platform.system", return_value="Windows"):
            session._start_manual_input_detection = lambda: None
            self.assertEqual(session.start()["status"], "running")
            self.assertEqual(session.pause()["status"], "paused")
            self.assertEqual(session.resume()["status"], "running")
            self.assertEqual(session.take_over()["status"], "takeover")
            self.assertEqual(session.stop()["status"], "stopped")

    def test_unknown_action_is_rejected_before_desktop_access(self):
        session = ComputerUseSession()
        with patch("app.computer_use.session.platform.system", return_value="Windows"):
            with self.assertRaisesRegex(ComputerUseError, "not allowed"):
                session.execute({"type": "run_shell", "command": "whoami"})

    def test_action_with_extra_arguments_is_rejected(self):
        session = ComputerUseSession()
        with patch("app.computer_use.session.platform.system", return_value="Windows"):
            with self.assertRaisesRegex(ComputerUseError, "not allowed"):
                session.execute({"type": "wait", "seconds": 1, "command": "anything"})

    def test_paused_session_rejects_new_input(self):
        session = ComputerUseSession()
        session._state = "paused"
        with patch("app.computer_use.session.platform.system", return_value="Windows"):
            with self.assertRaisesRegex(ComputerUseError, "suspended"):
                session.execute({"type": "wait", "seconds": 1})


if __name__ == "__main__":
    unittest.main()
