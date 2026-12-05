from pathlib import Path, PurePosixPath

from app.services.semgrep_service import run_semgrep
from app.services.ast_service import run_ast_analysis


def normalize_severity(severity):

    severity = severity.upper()

    if severity in ["ERROR", "CRITICAL", "HIGH"]:
        return "HIGH"

    if severity in ["WARNING", "MEDIUM"]:
        return "MEDIUM"

    return "LOW"


def normalize_finding_path(file_path: str, target_path: str) -> str:
    """Normalize a finding path relative to target_path using forward slashes."""
    if not file_path:
        return ""

    base_path = Path(target_path).resolve()
    raw_path = Path(file_path)

    if raw_path.is_absolute():
        resolved_path = raw_path.resolve()
        if resolved_path == base_path:
            return resolved_path.name
        if resolved_path.is_relative_to(base_path):
            return resolved_path.relative_to(base_path).as_posix()
        return resolved_path.name

    resolved_from_cwd = raw_path.resolve()
    if resolved_from_cwd == base_path:
        return resolved_from_cwd.name
    if resolved_from_cwd.is_relative_to(base_path):
        return resolved_from_cwd.relative_to(base_path).as_posix()

    normalized = PurePosixPath(file_path.replace("\\", "/")).as_posix()
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _append_finding(
    item: dict,
    findings: list[dict],
    seen_findings: set[tuple[str, int, str]],
    changed_lines_by_file: dict[str, set[int]] | None,
) -> None:
    if changed_lines_by_file is not None:
        changed_lines = changed_lines_by_file.get(item["file"])
        if changed_lines is None or item["line"] not in changed_lines:
            return

    key = (item["file"], item["line"], item["message"])
    if key not in seen_findings:
        findings.append(item)
        seen_findings.add(key)


def run_static_analysis(
    target_path: str,
    changed_lines_by_file: dict[str, set[int]] | None = None,
):

    semgrep_report = run_semgrep(target_path)
    ast_report = run_ast_analysis(target_path)

    findings: list[dict] = []
    seen_findings: set[tuple[str, int, str]] = set()

    # Process Semgrep findings
    for finding in semgrep_report["findings"]:

        item = {
            "source": "Semgrep",
            "rule_id": finding["check_id"],
            "file": normalize_finding_path(finding["path"], target_path),
            "severity": normalize_severity(
                finding["extra"]["severity"]
            ),
            "message": finding["extra"]["message"],
            "line": finding["start"]["line"]
        }

        _append_finding(item, findings, seen_findings, changed_lines_by_file)

    # Process AST findings
    for finding in ast_report["findings"]:

        item = {
            "source": "Python AST",
            "rule_id": finding["rule_id"],
            "file": normalize_finding_path(finding["file"], target_path),
            "severity": normalize_severity(finding["severity"]),
            "message": finding["message"],
            "line": finding["line"]
        }

        _append_finding(item, findings, seen_findings, changed_lines_by_file)

    return {
        "total_findings": len(findings),
        "findings": findings,
        "semgrep_errors": semgrep_report["errors"],
        "ast_errors": ast_report["errors"]
    }