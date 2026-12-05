
from app.services.github_pr_service import (
    get_pull_request_files,
    prepare_pr_code_for_review
)
from app.services.ai_review_service import (
    review_code,
    validate_findings
)


def main():
    owner = "s-sandhiya-06"
    repo = "reviewx-ai-code-reviewer"
    pr_number = 1

    # Fetch PR files
    files = get_pull_request_files(owner, repo, pr_number)

    print("Total PR files fetched:", len(files))

    # Review one file at a time
    for file in files:
        patch = file.get("patch")

        if not patch:
            continue

        filename = file["filename"]
        review_input = prepare_pr_code_for_review([file])

        print("\n===================================")
        print("Reviewing:", filename)
        print("===================================")

        try:
            ai_result = review_code(review_input)
            validated_result = validate_findings(ai_result, review_input)

            print("Findings:", validated_result["total_findings"])

            for finding in validated_result["findings"]:
                print("\nTitle:", finding["title"])
                print("Severity:", finding["severity"])
                print("File:", finding["file"])
                print("Line:", finding["line"])
                print("Description:", finding["description"])
                print("Suggestion:", finding["suggestion"])

        except Exception as e:
            print("Review failed:", e)


if __name__ == "__main__":
    main()
