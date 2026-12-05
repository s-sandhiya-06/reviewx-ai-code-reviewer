
from app.services.static_analysis_service import run_static_analysis
from app.services.ai_review_service import review_code, validate_findings


def run_complete_review(code: str, target_path: str):

    # 1. Run static analysis
    static_report = run_static_analysis(target_path)

    # 2. Run AI code review
    ai_report = review_code(code)

    # 3. Validate AI findings
    validated_ai_report = validate_findings(ai_report, code)

    # 4. Combine findings
    combined_findings = (
        static_report["findings"]
        + validated_ai_report["findings"]
    )

    return {
        "static_findings": len(static_report["findings"]),
        "ai_findings": validated_ai_report["total_findings"],
        "total_findings": len(combined_findings),
        "findings": combined_findings
    }
