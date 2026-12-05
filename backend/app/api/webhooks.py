
import hashlib
import hmac

from fastapi import APIRouter, Request, HTTPException
from app.core.config import settings
from app.tasks.review_tasks import review_github_pull_request

router = APIRouter(
    prefix="/webhooks",
    tags=["GitHub Webhooks"]
)

REVIEW_TRIGGER_ACTIONS = {
    "opened",
    "synchronize",
    "reopened",
    "ready_for_review",
}


def verify_signature(payload: bytes, signature: str):
    if not signature:
        return False

    expected_signature = "sha256=" + hmac.new(
        settings.GITHUB_WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(
        expected_signature,
        signature
    )


@router.post("/github")
async def github_webhook(request: Request):

    # Read the original request body
    payload = await request.body()

    # Get GitHub signature
    signature = request.headers.get(
        "X-Hub-Signature-256", ""
    )

    # Verify webhook authenticity
    if not verify_signature(payload, signature):
        raise HTTPException(
            status_code=401,
            detail="Invalid webhook signature"
        )

    event = request.headers.get("X-GitHub-Event")

    if event == "pull_request":
        try:
            data = await request.json()
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Invalid JSON payload"
            )

        if not isinstance(data, dict):
            raise HTTPException(
                status_code=400,
                detail="Invalid webhook payload"
            )

        action = data.get("action")
        repo_data = data.get("repository")
        repository = repo_data.get("full_name") if isinstance(repo_data, dict) else None
        pr_number = data.get("number")

        print("Pull Request Event Received!")
        print("Action:", action)
        print("Repository:", repository)
        print("PR Number:", pr_number)

        if action not in REVIEW_TRIGGER_ACTIONS:
            return {
                "message": "Pull request event ignored",
                "queued": False,
                "action": action,
                "repository": repository,
                "pull_request_number": pr_number
            }

        if not isinstance(repository, str) or "/" not in repository:
            raise HTTPException(
                status_code=400,
                detail="Invalid repository name"
            )

        repo_parts = repository.split("/")
        if len(repo_parts) != 2 or not repo_parts[0].strip() or not repo_parts[1].strip():
            raise HTTPException(
                status_code=400,
                detail="Invalid repository name"
            )

        owner, repo = repo_parts[0].strip(), repo_parts[1].strip()

        if isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number < 1:
            raise HTTPException(
                status_code=400,
                detail="Invalid pull request number"
            )

        review_github_pull_request.delay(owner, repo, pr_number)

        return {
            "message": "Pull request review queued",
            "queued": True,
            "action": action,
            "repository": repository,
            "pull_request_number": pr_number
        }

    return {
        "message": "Webhook received",
        "queued": False,
        "event": event
    }
