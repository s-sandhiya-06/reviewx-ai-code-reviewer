import json
import unittest
from unittest.mock import patch

from app.services.ai_review_service import extract_added_lines, review_code, validate_findings


class TestValidateFindings(unittest.TestCase):

    def test_accepts_correct_filename_and_line_without_llm_evidence(self):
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

    def test_rejects_incorrect_filename(self):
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
                    "evidence": "os.system(cmd)",
                    "description": "Unsanitized command execution.",
                    "suggestion": "Use subprocess.run without shell=True."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)
        self.assertEqual(validated["total_findings"], 0)
        self.assertEqual(validated["findings"], [])

    def test_rejects_incorrect_line_number_and_context_lines(self):
        sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,3 +1,4 @@
 import os
+os.system(cmd)
 print("done")
 return 0
"""
        ai_result = {
            "findings": [
                {
                    "title": "Context Line Finding",
                    "severity": "MEDIUM",
                    "category": "Reliability",
                    "file": "src/main.py",
                    "line": 1,
                    "description": "Points to unchanged context line.",
                    "suggestion": "N/A"
                },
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
                    "title": "Boolean Line Finding",
                    "severity": "LOW",
                    "category": "Bug",
                    "file": "src/main.py",
                    "line": True,
                    "description": "Invalid line type.",
                    "suggestion": "N/A"
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)
        self.assertEqual(validated["total_findings"], 0)
        self.assertEqual(validated["findings"], [])

    def test_rejects_deleted_line_reference(self):
        sample_code = """
File: src/auth.py
Status: modified

Changes:
@@ -5,4 +5,3 @@
 def verify(pw):
-    return pw == "admin123"
+    return check_hash(pw)
     return False
"""
        ai_result = {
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

        # Line 6 in the new file is "+    return check_hash(pw)", wait:
        # Let's test both: line 6 IS the added replacement line, while deleted-only hunk has no added line.
        deleted_only_diff = """
File: src/auth.py
Status: modified

Changes:
@@ -5,3 +5,2 @@
 def verify(pw):
-    return pw == "admin123"
     return False
"""
        rejected = validate_findings(ai_result, deleted_only_diff)
        self.assertEqual(rejected["total_findings"], 0)

        # And when a replacement line exists at line 6, evidence comes from the new added line, NOT the deleted line!
        replaced = validate_findings(ai_result, sample_code)
        self.assertEqual(replaced["total_findings"], 1)
        self.assertEqual(replaced["findings"][0]["evidence"], "return check_hash(pw)")

    def test_multiple_hunks_deleted_context_new_files_and_no_newline(self):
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
                    "severity": "HIGH",
                    "category": "Security",
                    "file": "app/new_module.py",
                    "line": 3,
                    "description": "Untrusted pickle.loads.",
                    "suggestion": "Use JSON."
                },
                {
                    "title": "Blank Added Line Should Be Rejected",
                    "severity": "LOW",
                    "category": "Style",
                    "file": "app/new_module.py",
                    "line": 2,
                    "description": "Blank line.",
                    "suggestion": "Remove."
                },
                {
                    "title": "Invalid Severity Should Be Rejected",
                    "severity": "INFO",
                    "category": "Style",
                    "file": "app/new_module.py",
                    "line": 1,
                    "description": "Info severity.",
                    "suggestion": "Ignore."
                }
            ]
        }

        validated = validate_findings(ai_result, sample_code)

        self.assertEqual(validated["total_findings"], 4)
        self.assertEqual(validated["findings"][0]["evidence"], "new_call()")
        self.assertEqual(validated["findings"][1]["evidence"], "++counter")
        self.assertEqual(validated["findings"][2]["evidence"], "eval(user_data)")
        self.assertEqual(validated["findings"][3]["evidence"], "data = pickle.loads(raw)")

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
    def test_review_code_and_validate_findings_replaces_llm_evidence(self, mock_generate):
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
        validated = validate_findings(ai_result, diff_input)

        self.assertEqual(validated["total_findings"], 1)
        self.assertEqual(
            validated["findings"][0]["evidence"],
            'cursor.execute(f"SELECT * FROM users WHERE name = \'{username}\'")'
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
