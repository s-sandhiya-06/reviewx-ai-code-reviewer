
from app.services.static_analysis_service import run_static_analysis
from app.services.ai_review_service import (
    review_code,
    validate_findings,
    verify_findings
)


def run_complete_review(
    code: str,
    target_path: str,
    changed_lines_by_file: dict[str, set[int]] | None = None,
):

    # 1. Run static analysis
    static_report = run_static_analysis(
        target_path,
        changed_lines_by_file=changed_lines_by_file,
    )

    verified_ai_findings = []

    try:
        # 2. Run AI code review
        ai_report = review_code(code)

        # 3. Validate AI findings using Python
        validated_ai_report = validate_findings(ai_report, code)

        # 4. Verify validated findings using AI
        verified_indices = verify_findings(
            validated_ai_report["findings"],
            code
        )

        verified_ai_findings = [
            validated_ai_report["findings"][index]
            for index in verified_indices
        ]
    except Exception as e:
        print("AI review stage failed; continuing with static findings:", e)
        verified_ai_findings = []

    # 5. Combine static and verified AI findings
    combined_findings = (
        static_report["findings"]
        + verified_ai_findings
    )

    return {
        "static_findings": len(static_report["findings"]),
        "ai_findings": len(verified_ai_findings),
        "total_findings": len(combined_findings),
        "findings": combined_findings
    }
