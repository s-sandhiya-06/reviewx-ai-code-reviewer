import json
import unittest
from unittest.mock import patch

from app.services.ai_review_service import (
    extract_added_lines,
    review_code,
    validate_findings,
    verify_findings
)


class TestValidateFindings(unittest.TestCase):

    def test_valid_finding_automatically_extracts_evidence(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,2 +1,3 @@
+user_input = input("Enter username: ")
+query = "SELECT * FROM users WHERE name = '" + user_input + "'"
+cursor.execute(query)
"""
        ai_result = {
            "findings": [
                {
                    "title": "SQL Injection",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": "User input is concatenated directly into an SQL query.",
                    "suggestion": "Use parameterized queries."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)

        self.assertEqual(validated["total_findings"], 1)
        self.assertEqual(len(validated["findings"]), 1)
        finding = validated["findings"][0]
        self.assertEqual(
            set(finding.keys()),
            {"title", "severity", "category", "file", "line", "evidence", "description", "suggestion"}
        )
        self.assertEqual(
            finding["evidence"],
            'query = "SELECT * FROM users WHERE name = \'" + user_input + "\'"'
        )

    def test_evidence_always_comes_from_diff_never_from_llm(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -10,2 +10,3 @@
 existing = True
+    token = "hardcoded-secret-123"
 return existing
"""
        ai_result = {
            "findings": [
                {
                    "title": "Hardcoded Secret",
                    "severity": "critical",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 11,
                    "evidence": "api_key = 'invented_by_ollama'",
                    "description": "Secret is hardcoded in source.",
                    "suggestion": "Load from environment variables."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)

        self.assertEqual(validated["total_findings"], 1)
        finding = validated["findings"][0]
        self.assertEqual(finding["severity"], "HIGH")
        self.assertEqual(finding["evidence"], 'token = "hardcoded-secret-123"')

    def test_rejects_wrong_filename(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,1 +1,2 @@
 import os
+os.system(cmd)
"""
        ai_result = {
            "findings": [
                {
                    "title": "Command Injection",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/other.py",
                    "line": 2,
                    "description": "Unsanitized command execution.",
                    "suggestion": "Use subprocess.run without shell=True."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)
        self.assertEqual(validated["total_findings"], 0)
        self.assertEqual(validated["findings"], [])

    def test_rejects_context_and_deleted_lines(self):
        deleted_only_diff = """
File: src/auth.py
Status: modified

Changes:
@@ -5,3 +5,2 @@
 def verify(pw):
-    return pw == "admin123"
     return False
"""
        replacement_diff = """
File: src/auth.py
Status: modified

Changes:
@@ -5,4 +5,3 @@
 def verify(pw):
-    return pw == "admin123"
+    return check_hash(pw)
     return False
"""
        context_finding = {
            "findings": [
                {
                    "title": "Context Line Finding",
                    "severity": "MEDIUM",
                    "category": "Reliability",
                    "file": "src/auth.py",
                    "line": 5,
                    "description": "Points to unchanged context line.",
                    "suggestion": "N/A"
                }
            ]
        }
        deleted_finding = {
            "findings": [
                {
                    "title": "Deleted Hardcoded Password",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/auth.py",
                    "line": 6,
                    "evidence": 'return pw == "admin123"',
                    "description": "Hardcoded password check.",
                    "suggestion": "Use hashed comparison."
                }
            ]
        }

        self.assertEqual(validate_findings(context_finding, deleted_only_diff)["total_findings"], 0)
        self.assertEqual(validate_findings(deleted_finding, deleted_only_diff)["total_findings"], 0)

        # When line 6 is a new replacement line, evidence comes from the added line, never the deleted one.
        replaced = validate_findings(deleted_finding, replacement_diff)
        self.assertEqual(replaced["total_findings"], 1)
        self.assertEqual(replaced["findings"][0]["evidence"], "return check_hash(pw)")

    def test_rejects_invalid_line_numbers_and_boolean_lines(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,3 +1,5 @@
 import os
+os.system(cmd)
+
 print("done")
 return 0
"""
        ai_result = {
            "findings": [
                {
                    "title": "Out Of Range Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": 99,
                    "description": "Points outside diff.",
                    "suggestion": "N/A"
                },
                {
                    "title": "Zero Line Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": 0,
                    "description": "Non-positive line number.",
                    "suggestion": "N/A"
                },
                {
                    "title": "Negative Line Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": -2,
                    "description": "Negative line number.",
                    "suggestion": "N/A"
                },
                {
                    "title": "Boolean Line Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": True,
                    "description": "Boolean line type.",
                    "suggestion": "N/A"
                },
                {
                    "title": "String Line Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": "2",
                    "description": "String line type.",
                    "suggestion": "N/A"
                },
                {
                    "title": "Blank Added Line Finding",
                    "severity": "LOW",
                    "category": "Style",
                    "file": "src/main.py",
                    "line": 3,
                    "description": "Blank line should be ignored.",
                    "suggestion": "Remove."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)
        self.assertEqual(validated["total_findings"], 0)
        self.assertEqual(validated["findings"], [])

    def test_multiple_findings_with_valid_evidence(self):
        sample_code = r"""
File: app/service.py
Status: modified

Changes:
@@ -10,3 +10,3 @@ def first():
     x = 1
-    old_call()
+    new_call()
     y = 2
@@ -30,2 +30,4 @@ def second():
     a = 1
+    ++counter
\ No newline at end of file
+    eval(user_data)
     b = 2

File: app/new_module.py
Status: added

Changes:
@@ -0,0 +1,3 @@
+import pickle
+
+data = pickle.loads(raw)
"""
        ai_result = {
            "findings": [
                {
                    "title": "First Hunk Issue",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "app/service.py",
                    "line": 11,
                    "description": "Check new_call.",
                    "suggestion": "Validate args."
                },
                {
                    "title": "Second Hunk Plus Prefix Line",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "app/service.py",
                    "line": 31,
                    "description": "Invalid Python syntax ++counter.",
                    "suggestion": "Use counter += 1."
                },
                {
                    "title": "Code Injection",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "app/service.py",
                    "line": 32,
                    "evidence": "fabricated()",
                    "description": "eval on untrusted input.",
                    "suggestion": "Use json.loads."
                },
                {
                    "title": "Unsafe Deserialization",
                    "severity": "MEDIUM",
                    "category": "Security",
                    "file": "app/new_module.py",
                    "line": 3,
                    "description": "Untrusted pickle.loads.",
                    "suggestion": "Use JSON."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)

        self.assertEqual(validated["total_findings"], 4)
        self.assertEqual(validated["findings"][0]["evidence"], "new_call()")
        self.assertEqual(validated["findings"][1]["evidence"], "++counter")
        self.assertEqual(validated["findings"][2]["evidence"], "eval(user_data)")
        self.assertEqual(validated["findings"][3]["evidence"], "data = pickle.loads(raw)")

    def test_rejects_missing_or_malformed_fields(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,1 +1,2 @@
 import os
+os.system(cmd)
"""
        ai_result = {
            "findings": [
                "not-a-dict",
                {
                    "title": "Missing Suggestion",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": "Missing suggestion field."
                },
                {
                    "title": "   ",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": "Blank title.",
                    "suggestion": "Provide a title."
                },
                {
                    "title": "Non-String Description",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": 123,
                    "suggestion": "Use string."
                },
                {
                    "title": "Invalid Severity",
                    "severity": "INFO",
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": "Unsupported severity.",
                    "suggestion": "Use HIGH, MEDIUM, or LOW."
                },
                {
                    "title": "Non-String Severity",
                    "severity": 5,
                    "category": "Security",
                    "file": "src/main.py",
                    "line": 2,
                    "description": "Non-string severity.",
                    "suggestion": "Use HIGH, MEDIUM, or LOW."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)
        self.assertEqual(validated["total_findings"], 0)
        self.assertEqual(validated["findings"], [])

        # Malformed top-level result payloads are also handled safely.
        self.assertEqual(validate_findings("invalid", sample_code), {"findings": [], "total_findings": 0})
        self.assertEqual(validate_findings({"findings": "not-a-list"}, sample_code), {"findings": [], "total_findings": 0})

    def test_raw_unified_diff_without_file_section_header(self):
        raw_diff = """diff --git a/src/new_file.py b/src/new_file.py
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/src/new_file.py
@@ -0,0 +1,2 @@
+def run(cmd):
+    os.system(cmd)
"""
        added = extract_added_lines(raw_diff)
        self.assertEqual(
            added,
            {"src/new_file.py": {1: "def run(cmd):", 2: "os.system(cmd)"}}
        )

    @patch("app.services.ai_review_service.generate_ai_response")
    def test_review_code_prompt_omits_code_snippet_and_validate_uses_diff_evidence(self, mock_generate):
        diff_input = """
File: src/db.py
Status: modified

Changes:
@@ -1,2 +1,3 @@
 def get_user(cursor, username):
+    cursor.execute(f"SELECT * FROM users WHERE name = '{username}'")
     return cursor.fetchone()
"""
        mock_generate.return_value = json.dumps({
            "findings": [
                {
                    "title": "SQL Injection",
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "src/db.py",
                    "line": 2,
                    "evidence": "cursor.execute('SELECT * FROM users')",
                    "description": "Formatted string in SQL query.",
                    "suggestion": "Use parameterized query placeholders."
                }
            ]
        })

        ai_result = review_code(diff_input)
        sent_prompt = mock_generate.call_args[0][0]
        self.assertNotIn("code_snippet", sent_prompt)

        validated = validate_findings(ai_result, diff_input)

        self.assertEqual(validated["total_findings"], 1)
        self.assertEqual(
            validated["findings"][0]["evidence"],
            'cursor.execute(f"SELECT * FROM users WHERE name = \'{username}\'")'
        )


    @patch("app.services.ai_review_service.generate_ai_response")
    def test_verify_findings_accepts_valid_indices(self, mock_generate):
        findings = [
            {"title": "SQL Injection", "line": 2},
            {"title": "False Positive", "line": 5}
        ]

        mock_generate.return_value = json.dumps({
            "verified_indices": [0]
        })

        result = verify_findings(findings, "sample diff")

        self.assertEqual(result, [0])
        mock_generate.assert_called_once()

    @patch("app.services.ai_review_service.generate_ai_response")
    def test_verify_findings_rejects_invalid_response(self, mock_generate):
        findings = [{"title": "SQL Injection", "line": 2}]

        mock_generate.return_value = json.dumps({
            "verified_indices": [5]
        })

        result = verify_findings(findings, "sample diff")

        self.assertEqual(result, [])

    @patch("app.services.ai_review_service.generate_ai_response")
    def test_verify_findings_skips_empty_findings(self, mock_generate):
        result = verify_findings([], "sample diff")

        self.assertEqual(result, [])
        mock_generate.assert_not_called()
    @patch("app.services.ai_review_service.generate_ai_response")
    def test_verify_findings_handles_ollama_failure(self, mock_generate):
        findings = [{"title": "SQL Injection", "line": 2}]

        mock_generate.side_effect = RuntimeError("Ollama unavailable")

        result = verify_findings(findings, "sample diff")

        self.assertEqual(result, [])
        mock_generate.assert_called_once()

if __name__ == "__main__":
    unittest.main(verbosity=2)
