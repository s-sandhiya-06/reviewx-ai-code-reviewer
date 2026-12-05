
import hashlib
import hmac
import json
import unittest

from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings


class TestGitHubWebhook(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(app)

        self.payload = {
            "action": "opened",
            "number": 1,
            "repository": {
                "full_name": "s-sandhiya-06/reviewx-ai-code-reviewer"
            }
        }

        self.body = json.dumps(self.payload).encode("utf-8")

    def generate_signature(self):
        return "sha256=" + hmac.new(
            settings.GITHUB_WEBHOOK_SECRET.encode("utf-8"),
            self.body,
            hashlib.sha256
        ).hexdigest()

    def test_valid_signature(self):
        headers = {
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": self.generate_signature()
        }

        response = self.client.post(
            "/webhooks/github",
            content=self.body,
            headers=headers
        )

        self.assertEqual(response.status_code, 200)

    def test_invalid_signature(self):
        headers = {
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": "sha256=invalid"
        }

        response = self.client.post(
            "/webhooks/github",
            content=self.body,
            headers=headers
        )

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
