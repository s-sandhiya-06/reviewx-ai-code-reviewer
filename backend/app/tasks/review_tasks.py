import tempfile

from app.core.celery_app import celery_app
from app.services.diff_service import extract_changed_lines
from app.services.github_pr_service import (
    download_changed_files,
    get_pull_request_files,
    get_pull_request_head_sha,
    prepare_pr_code_for_review,
)
from app.services.review_pipeline_service import run_complete_review


@celery_app.task
def test_background_task(message: str):
    return {
        "status": "success",
        "message": message,
    }


@celery_app.task
def review_github_pull_request(owner: str, repo: str, pr_number: int):
    repository = f"{owner}/{repo}"

    files = get_pull_request_files(owner, repo, pr_number)
    head_sha = get_pull_request_head_sha(owner, repo, pr_number)
    code = prepare_pr_code_for_review(files)
    changed_lines_by_file = {
        file["filename"]: extract_changed_lines(file.get("patch"))
        for file in files
        if file.get("patch")
    }

    if not code.strip():
        return {
            "status": "skipped",
            "message": "No reviewable diff found for pull request.",
            "repository": repository,
            "pull_request_number": pr_number,
            "head_sha": head_sha,
            "downloaded_files": [],
            "skipped_files": [],
        }

    with tempfile.TemporaryDirectory() as target_dir:
        download_result = download_changed_files(
            owner,
            repo,
            files,
            head_sha,
            target_dir,
        )

        if download_result["total_downloaded"] == 0:
            return {
                "status": "skipped",
                "message": "No changed files could be downloaded for review.",
                "repository": repository,
                "pull_request_number": pr_number,
                "head_sha": head_sha,
                "downloaded_files": download_result["downloaded_files"],
                "skipped_files": download_result["skipped_files"],
            }

        review = run_complete_review(code, target_dir, changed_lines_by_file)

    return {
        "status": "success",
        "repository": repository,
        "pull_request_number": pr_number,
        "head_sha": head_sha,
        "downloaded_files": download_result["downloaded_files"],
        "skipped_files": download_result["skipped_files"],
        "review": review,
    }
