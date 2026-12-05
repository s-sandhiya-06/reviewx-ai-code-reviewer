
import argparse

from app.services.github_pr_service import (
    get_pull_request_files,
    prepare_pr_code_for_review
)
from app.services.ai_review_service import (
    review_code,
    validate_findings,
    verify_findings
)

def main(target_file: str | None = None):
    owner = "s-sandhiya-06"
    repo = "reviewx-ai-code-reviewer"
    pr_number = 1

    # Fetch PR files
    files = get_pull_request_files(owner, repo, pr_number)

    print("Total PR files fetched:", len(files))

    if target_file:
        normalized_target = target_file.strip().replace("\\", "/")
        print("Filtering PR files for:", normalized_target)
        files = [file for file in files if file["filename"] == normalized_target]
        if not files:
            print(f"No matching PR file found for: {normalized_target}")
            return

    reviewable_files = [file for file in files if file.get("patch")]
    if not reviewable_files:
        print("No files with available patches to review.")
        return

    total_to_review = len(reviewable_files)
    print("Files to review:", total_to_review)

    # Review one file at a time
    for idx, file in enumerate(reviewable_files, start=1):
        filename = file["filename"]
        review_input = prepare_pr_code_for_review([file])

        print("\n===================================")
        print(f"[{idx}/{total_to_review}] Reviewing: {filename}")
        print("===================================")

        try:
            print(f"[{idx}/{total_to_review}] Sending AI review request for {filename}...")
            ai_result = review_code(review_input)
            validated_result = validate_findings(ai_result, review_input)
            verified_indices = verify_findings(
                validated_result["findings"],
                review_input
            )

            verified_findings = [
                validated_result["findings"][index]
                for index in verified_indices
            ]
            print(f"[{idx}/{total_to_review}] Completed AI review for {filename}.")
            print("Stage 1 findings:", validated_result["total_findings"])
            print("Stage 2 verified findings:", len(verified_findings))
            print("Findings:", validated_result["total_findings"])

            for finding in verified_findings:
                print("\nTitle:", finding["title"])
                print("Severity:", finding["severity"])
                print("File:", finding["file"])
                print("Line:", finding["line"])
                print("Description:", finding["description"])
                print("Suggestion:", finding["suggestion"])

        except Exception as e:
            print(f"[{idx}/{total_to_review}] Review failed for {filename}: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Fetch GitHub PR files and run AI review."
    )
    parser.add_argument(
        "filename",
        nargs="?",
        help="Optional PR file path to review (e.g. backend/app/services/ast_service.py).",
    )
    parser.add_argument(
        "-f",
        "--file",
        dest="file_flag",
        help="Optional PR file path to review.",
    )
    args = parser.parse_args()
    main(target_file=args.file_flag or args.filename)
