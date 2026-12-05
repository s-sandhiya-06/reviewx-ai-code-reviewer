import hashlib
import hmac
import json
import unittest
from unittest.mock import patch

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

    def generate_signature(self, body: bytes | None = None):
        raw_body = self.body if body is None else body
        return "sha256=" + hmac.new(
            settings.GITHUB_WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256
        ).hexdigest()

    @patch("app.api.webhooks.review_github_pull_request.delay")
    def test_valid_signature(self, mock_delay):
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
        data = response.json()
        self.assertTrue(data["queued"])
        mock_delay.assert_called_once_with("s-sandhiya-06", "reviewx-ai-code-reviewer", 1)

    @patch("app.api.webhooks.review_github_pull_request.delay")
    def test_invalid_signature(self, mock_delay):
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
        mock_delay.assert_not_called()

    @patch("app.api.webhooks.review_github_pull_request.delay")
    def test_supported_pull_request_actions_queue_tasks(self, mock_delay):
        for action in ("synchronize", "reopened", "ready_for_review"):
            with self.subTest(action=action):
                mock_delay.reset_mock()
                payload = {
                    "action": action,
                    "number": 42,
                    "repository": {
                        "full_name": "s-sandhiya-06/reviewx-ai-code-reviewer"
                    }
                }
                body = json.dumps(payload).encode("utf-8")
                headers = {
                    "X-GitHub-Event": "pull_request",
                    "X-Hub-Signature-256": self.generate_signature(body)
                }

                response = self.client.post(
                    "/webhooks/github",
                    content=body,
                    headers=headers
                )

                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertTrue(data["queued"])
                self.assertEqual(data["action"], action)
                mock_delay.assert_called_once_with("s-sandhiya-06", "reviewx-ai-code-reviewer", 42)

    @patch("app.api.webhooks.review_github_pull_request.delay")
    def test_unsupported_actions_and_non_pr_events_do_not_queue_tasks(self, mock_delay):
        for action in ("closed", "labeled", "edited"):
            with self.subTest(action=action):
                payload = {
                    "action": action,
                    "number": 1,
                    "repository": {
                        "full_name": "s-sandhiya-06/reviewx-ai-code-reviewer"
                    }
                }
                body = json.dumps(payload).encode("utf-8")
                headers = {
                    "X-GitHub-Event": "pull_request",
                    "X-Hub-Signature-256": self.generate_signature(body)
                }

                response = self.client.post(
                    "/webhooks/github",
                    content=body,
                    headers=headers
                )

                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.json()["queued"])
                mock_delay.assert_not_called()

        push_body = json.dumps({"ref": "refs/heads/main"}).encode("utf-8")
        push_headers = {
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": self.generate_signature(push_body)
        }
        push_response = self.client.post(
            "/webhooks/github",
            content=push_body,
            headers=push_headers
        )
        self.assertEqual(push_response.status_code, 200)
        self.assertFalse(push_response.json()["queued"])
        mock_delay.assert_not_called()

    @patch("app.api.webhooks.review_github_pull_request.delay")
    def test_invalid_repository_or_pr_number_rejected_without_queuing(self, mock_delay):
        invalid_payloads = [
            {"action": "opened", "number": 1, "repository": {"full_name": "invalid-repo"}},
            {"action": "opened", "number": 0, "repository": {"full_name": "owner/repo"}},
            {"action": "opened", "number": True, "repository": {"full_name": "owner/repo"}},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                body = json.dumps(payload).encode("utf-8")
                headers = {
                    "X-GitHub-Event": "pull_request",
                    "X-Hub-Signature-256": self.generate_signature(body)
                }

                response = self.client.post(
                    "/webhooks/github",
                    content=body,
                    headers=headers
                )

                self.assertEqual(response.status_code, 400)
                mock_delay.assert_not_called()


if __name__ == "__main__":
    unittest.main()
