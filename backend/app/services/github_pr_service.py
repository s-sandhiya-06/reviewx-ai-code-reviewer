
import base64
from pathlib import Path, PurePosixPath, PureWindowsPath

import httpx

from app.core.github_client import get_installation_access_token


GITHUB_API = "https://api.github.com"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
}


def get_pull_request_files(owner: str, repo: str, pr_number: int):

    token = get_installation_access_token()

    headers = {
        **HEADERS,
        "Authorization": f"Bearer {token}"
    }

    files = []
    page = 1

    while True:
        response = httpx.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/files",
            headers=headers,
            params={
                "per_page": 100,
                "page": page
            },
            timeout=30
        )

        response.raise_for_status()

        page_files = response.json()

        if not page_files:
            break

        for file in page_files:
            files.append({
                "filename": file["filename"],
                "status": file["status"],
                "additions": file["additions"],
                "deletions": file["deletions"],
                "changes": file["changes"],
                "patch": file.get("patch")
            })

        page += 1

    return files

def prepare_pr_code_for_review(files: list):

    review_parts = []

    for file in files:

        filename = file["filename"]
        patch = file.get("patch")

        # Skip files without available patches
        if not patch:
            continue

        review_parts.append(
            f"""
File: {filename}
Status: {file['status']}

Changes:
{patch}
"""
        )

    return "\n".join(review_parts)


def get_pull_request_head_sha(owner: str, repo: str, pr_number: int):

    token = get_installation_access_token()

    headers = {
        **HEADERS,
        "Authorization": f"Bearer {token}"
    }

    response = httpx.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}",
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    return response.json()["head"]["sha"]


def get_file_content_at_commit(owner: str, repo: str, filename: str, commit_sha: str):

    token = get_installation_access_token()

    headers = {
        **HEADERS,
        "Authorization": f"Bearer {token}"
    }

    response = httpx.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/contents/{filename}",
        headers=headers,
        params={"ref": commit_sha},
        timeout=30
    )

    response.raise_for_status()

    data = response.json()
    return base64.b64decode(data["content"]).decode("utf-8")


def download_changed_files(
    owner: str,
    repo: str,
    files: list,
    commit_sha: str,
    target_dir: str,
):
    base_dir = Path(target_dir).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    downloaded_files = []
    skipped_files = []

    for file in files:
        if file.get("status") == "removed":
            continue

        filename = file.get("filename")
        if not isinstance(filename, str) or not filename or "\x00" in filename:
            if isinstance(filename, str):
                skipped_files.append(filename)
            continue

        normalized = filename.replace("\\", "/")
        win_path = PureWindowsPath(filename)
        if (
            filename.startswith(("/", "\\"))
            or PurePosixPath(filename).is_absolute()
            or win_path.is_absolute()
            or bool(win_path.drive)
            or ".." in PurePosixPath(normalized).parts
        ):
            skipped_files.append(filename)
            continue

        try:
            dest_path = (base_dir / normalized).resolve()
            if not dest_path.is_relative_to(base_dir) or dest_path == base_dir:
                skipped_files.append(filename)
                continue

            content = get_file_content_at_commit(owner, repo, filename, commit_sha)
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_text(content, encoding="utf-8")
            downloaded_files.append(filename)
        except Exception:
            skipped_files.append(filename)

    return {
        "downloaded_files": downloaded_files,
        "skipped_files": skipped_files,
        "total_downloaded": len(downloaded_files),
    }
