import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app


class EngineAuthTests(unittest.TestCase):
    def test_api_rejects_requests_without_the_per_launch_token(self):
        with patch.dict(os.environ, {"NEXUS_ENGINE_TOKEN": "expected-token"}):
            client = TestClient(app)
            response = client.get("/api/computer/session")
        self.assertEqual(response.status_code, 401)

    def test_api_accepts_the_matching_per_launch_token(self):
        with patch.dict(os.environ, {"NEXUS_ENGINE_TOKEN": "expected-token"}):
            client = TestClient(app)
            response = client.get("/api/computer/session", headers={"X-Nexus-Token": "expected-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "stopped")


if __name__ == "__main__":
    unittest.main()
