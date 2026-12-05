import json
import re
from app.services.ollama_service import generate_ai_response


_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def review_code(code: str):

    prompt = f"""
You are an expert software engineer reviewing GitHub Pull Request changes.

Analyze the provided GitHub diff for genuine:
1. Security vulnerabilities
2. Bugs and logical errors
3. Performance problems
4. Reliability issues

IMPORTANT RULES:

1. Review only added or modified code.
2. Lines starting with + are added lines.
3. Lines starting with - are deleted lines. Never report issues on deleted lines.
4. Use the exact filename shown in the File section.
5. Use the exact new-file line number of the added + line from the diff.
6. Count new-file line numbers starting from the + value in the @@ hunk header (for @@ -1,2 +1,3 @@, the first line is 1; do not increment for - lines).
7. Never invent filenames or line numbers.
8. Report only genuine, actionable issues.
9. Do not report generic security recommendations.
10. Do not report code that is already implemented correctly.
11. Do not assume a vulnerability exists without clear justification in the added code.
12. Do not flag code merely because it could theoretically be misused.
13. Do not report information disclosure merely because a function returns data, a dictionary, API response, or review report.
14. Report information disclosure only when the added code demonstrates a concrete exposure of sensitive information to an unauthorized or unintended recipient.
15. Do not classify normal data processing, storing, combining, or returning results as a security vulnerability without a specific attack scenario.
16. Do not recommend JWTs, hashing, encryption, or other security mechanisms as generic replacements for ordinary data structures.
17. Do not report a function call as vulnerable merely because it processes potentially sensitive data.
18. For every security finding, explain:
    - What specific vulnerability exists.
    - How an attacker could exploit it.
    - What security boundary or sensitive resource is affected.
19. Do not invent an attack scenario or assume missing security controls are absent.
20. Distinguish code that detects or analyzes dangerous patterns from code that actually executes those patterns.
21. If the diff does not provide sufficient evidence of a genuine, actionable issue, omit the finding.

STRICT OUTPUT FORMAT:

Return ONLY one valid JSON object in this exact structure:

{{
    "findings": [
        {{
            "title": "Short issue title",
            "severity": "HIGH",
            "category": "Security",
            "file": "exact/path/to/file.py",
            "line": 10,
            "description": "Explain why this exact code causes a problem",
            "suggestion": "Explain how to fix it"
        }}
    ]
}}

Every finding MUST contain all seven fields:
title, severity, category, file, line, description, suggestion.

Additional requirements:
- Severity must be HIGH, MEDIUM or LOW.
- Line must be a positive integer pointing to an added (+) line.
- Filename must match the input exactly.
- Do not return total_findings, source, rule_id,
  semgrep_errors or ast_errors.
- Do not include Markdown outside the JSON.

If no genuine issues exist, return:
{{"findings": []}}

GitHub Pull Request Changes:
{code}
"""

    response = generate_ai_response(prompt)

    print("\n===== RAW OLLAMA RESPONSE =====")
    print(response)
    print("\n===== END RAW RESPONSE =====")

    try:
        result = json.loads(response)
    except json.JSONDecodeError as e:
        raise ValueError("AI returned invalid JSON") from e

    required_fields = (
        "title",
        "severity",
        "category",
        "file",
        "line",
        "description",
        "suggestion",
    )

    if isinstance(result, dict):
        if "findings" in result:
            if not isinstance(result["findings"], list):
                raise ValueError("Invalid AI response format: 'findings' must be a list")
            return result

        if all(field in result for field in required_fields):
            return {"findings": [result]}

        raise ValueError("Invalid AI response format: missing 'findings' key or required finding fields")

    if isinstance(result, list) and len(result) == 0:
        return {"findings": []}

    raise ValueError("Invalid AI response format")


def verify_findings(findings: list, code: str):
    """Verify potential AI findings against the actual PR diff."""

    if not findings:
        return []

    prompt = f"""
You are a strict senior software engineer verifying potential
GitHub Pull Request code review findings.

You must independently examine each finding against the supplied diff.

Accept a finding ONLY if:
1. The described issue is genuinely present in the added code.
2. The explanation matches the actual code behavior.
3. The issue is actionable and not speculative.
4. The finding is not based on an invented attack scenario.
5. The issue is not already handled by surrounding code.

Reject findings that:
- Describe normal or safe code as vulnerable.
- Confuse code that detects dangerous patterns with code that executes them.
- Assume missing security controls without evidence.
- Make generic security recommendations.
- Cannot be established from the supplied diff.

CRITICAL OUTPUT RULES:

You are NOT generating a code review report.
You are NOT allowed to return findings, descriptions, suggestions,
severity, or any other review fields.

Your ONLY task is to decide which existing findings are genuine.

Return exactly this JSON structure:

{{"verified_indices": [0]}}

The numbers must be zero-based indexes from POTENTIAL FINDINGS.

If finding 0 is genuine, include 0.
If finding 1 is genuine, include 1.
If none are genuine, return {{"verified_indices": []}}.

Do not copy or rewrite the original findings.
Do not return a "findings" property.
Return JSON only, with no Markdown.

POTENTIAL FINDINGS:
{json.dumps(findings, indent=2)}

PULL REQUEST DIFF:
{code}
"""

    try:
        response = generate_ai_response(prompt)
    except Exception:
        return []

    try:
        result = json.loads(response)

        if (
            not isinstance(result, dict)
            or not isinstance(result.get("verified_indices"), list)
        ):
            return []

        verified_indices = result["verified_indices"]

        if not all(
            isinstance(index, int)
            and not isinstance(index, bool)
            and 0 <= index < len(findings)
            for index in verified_indices
        ):
            return []

        return list(dict.fromkeys(verified_indices))

    except (json.JSONDecodeError, TypeError):
        return []

def extract_added_lines(code: str):
    """Extract a mapping of {filename: {new_line_number: source_line}} for added diff lines."""
    added_lines = {}

    current_file = None
    current_line = None
    remaining_old = 0
    remaining_new = 0
    has_explicit_file_header = False

    for line in code.splitlines():
        if line.startswith("File: "):
            current_file = line[6:].strip()
            current_line = None
            remaining_old = 0
            remaining_new = 0
            has_explicit_file_header = True
            continue

        if line.startswith("diff --git "):
            current_file = None
            current_line = None
            remaining_old = 0
            remaining_new = 0
            has_explicit_file_header = False
            continue

        if line.startswith("@@"):
            match = _HUNK_HEADER_RE.match(line)
            if match:
                remaining_old = int(match.group(2)) if match.group(2) is not None else 1
                current_line = int(match.group(3))
                remaining_new = int(match.group(4)) if match.group(4) is not None else 1
            else:
                current_line = None
                remaining_old = 0
                remaining_new = 0
            continue

        if current_line is None:
            if line.startswith("+++ ") and not has_explicit_file_header:
                path = line[4:].strip()
                if path == "/dev/null":
                    current_file = None
                else:
                    current_file = path.removeprefix("b/")
            continue

        if line.startswith("\\"):
            # Diff metadata such as "\ No newline at end of file"
            continue

        if line.startswith("+"):
            if current_file:
                added_lines.setdefault(current_file, {})[current_line] = line[1:].strip()
            current_line += 1
            if remaining_new > 0:
                remaining_new -= 1
        elif line.startswith("-"):
            if remaining_old > 0:
                remaining_old -= 1
        elif line.startswith(" ") or (line == "" and remaining_old > 0 and remaining_new > 0):
            current_line += 1
            if remaining_old > 0:
                remaining_old -= 1
            if remaining_new > 0:
                remaining_new -= 1
        else:
            continue

        if remaining_old == 0 and remaining_new == 0:
            current_line = None

    return added_lines


def validate_findings(result: dict, code: str):

    required_fields = [
        "title",
        "severity",
        "category",
        "file",
        "line",
        "description",
        "suggestion"
    ]

    severity_mapping = {
        "CRITICAL": "HIGH",
        "HIGH": "HIGH",
        "MEDIUM": "MEDIUM",
        "LOW": "LOW"
    }

    if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
        return {
            "findings": [],
            "total_findings": 0
        }

    validated_findings = []
    added_lines = extract_added_lines(code)

    for finding in result["findings"]:

        if not isinstance(finding, dict):
            continue

        if not all(field in finding for field in required_fields):
            continue

        # Normalize severity
        severity = finding["severity"]

        if not isinstance(severity, str):
            continue

        severity = severity.strip().upper()

        if severity not in severity_mapping:
            continue

        # Validate line number
        line_number = finding["line"]
        if isinstance(line_number, bool) or not isinstance(line_number, int) or line_number < 1:
            continue

        # Validate text fields
        if not all(
            isinstance(finding[field], str) and finding[field].strip()
            for field in required_fields
            if field != "line"
        ):
            continue

        # Extract actual added source line from the diff (never trust LLM evidence)
        file_lines = added_lines.get(finding["file"], {})
        actual_line = file_lines.get(line_number)

        if not actual_line:
            continue

        validated_finding = {
            "title": finding["title"],
            "severity": severity_mapping[severity],
            "category": finding["category"],
            "file": finding["file"],
            "line": line_number,
            "evidence": actual_line,
            "description": finding["description"],
            "suggestion": finding["suggestion"]
        }

        validated_findings.append(validated_finding)

    return {
        "findings": validated_findings,
        "total_findings": len(validated_findings)
    }
