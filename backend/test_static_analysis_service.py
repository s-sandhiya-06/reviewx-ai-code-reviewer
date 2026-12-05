import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.static_analysis_service import (
    normalize_finding_path,
    run_static_analysis,
)


class TestStaticAnalysisService(unittest.TestCase):

    def test_absolute_path_inside_target_dir_returns_relative_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target_path = Path(temp_dir)
            nested_file = target_path / "backend" / "app" / "main.py"
            nested_file.parent.mkdir(parents=True, exist_ok=True)
            nested_file.write_text("print('hello')\n", encoding="utf-8")

            normalized = normalize_finding_path(str(nested_file), str(target_path))

            self.assertEqual(normalized, "backend/app/main.py")

    def test_windows_relative_path_normalized_to_forward_slashes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            windows_relative_path = r"backend\app\services\ast_service.py"

            normalized = normalize_finding_path(windows_relative_path, temp_dir)

            self.assertEqual(normalized, "backend/app/services/ast_service.py")

    def test_path_outside_target_dir_does_not_expose_temp_path(self):
        with tempfile.TemporaryDirectory() as target_dir, tempfile.TemporaryDirectory() as outside_dir:
            outside_file = Path(outside_dir) / "nested" / "secret.py"
            outside_file.parent.mkdir(parents=True, exist_ok=True)
            outside_file.write_text("x = 1\n", encoding="utf-8")

            normalized = normalize_finding_path(str(outside_file), target_dir)

            self.assertEqual(normalized, "secret.py")
            self.assertNotIn(str(Path(outside_dir).resolve()), normalized)
            self.assertNotIn("\\", normalized)

    def test_empty_path_returns_empty_string(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertEqual(normalize_finding_path("", temp_dir), "")

    @patch("app.services.static_analysis_service.run_ast_analysis")
    @patch("app.services.static_analysis_service.run_semgrep")
    def test_run_static_analysis_without_filter_retains_all_findings(
        self,
        mock_semgrep,
        mock_ast,
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            file_a = Path(temp_dir) / "app" / "a.py"
            file_b = Path(temp_dir) / "app" / "b.py"

            mock_semgrep.return_value = {
                "findings": [
                    {
                        "check_id": "semgrep.eval",
                        "path": str(file_a),
                        "extra": {"severity": "ERROR", "message": "Avoid eval"},
                        "start": {"line": 10},
                    }
                ],
                "errors": [],
            }
            mock_ast.return_value = {
                "findings": [
                    {
                        "rule_id": "AST002",
                        "file": str(file_b),
                        "severity": "LOW",
                        "message": "Bare except",
                        "line": 20,
                    }
                ],
                "errors": [],
            }

            report = run_static_analysis(temp_dir, changed_lines_by_file=None)

            self.assertEqual(report["total_findings"], 2)
            self.assertEqual(
                [(f["source"], f["file"], f["line"]) for f in report["findings"]],
                [
                    ("Semgrep", "app/a.py", 10),
                    ("Python AST", "app/b.py", 20),
                ],
            )

    @patch("app.services.static_analysis_service.run_ast_analysis")
    @patch("app.services.static_analysis_service.run_semgrep")
    def test_run_static_analysis_filters_semgrep_and_ast_by_changed_lines(
        self,
        mock_semgrep,
        mock_ast,
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            changed_file = Path(temp_dir) / "app" / "changed.py"
            unchanged_file = Path(temp_dir) / "app" / "other.py"

            mock_semgrep.return_value = {
                "findings": [
                    {
                        "check_id": "semgrep.added",
                        "path": str(changed_file),
                        "extra": {"severity": "WARNING", "message": "Semgrep on added line"},
                        "start": {"line": 5},
                    },
                    {
                        "check_id": "semgrep.unchanged",
                        "path": str(changed_file),
                        "extra": {"severity": "ERROR", "message": "Semgrep on unchanged line"},
                        "start": {"line": 99},
                    },
                    {
                        "check_id": "semgrep.missing_file",
                        "path": str(unchanged_file),
                        "extra": {"severity": "ERROR", "message": "Semgrep in untouched file"},
                        "start": {"line": 5},
                    },
                ],
                "errors": [],
            }
            mock_ast.return_value = {
                "findings": [
                    {
                        "rule_id": "AST001",
                        "file": str(changed_file),
                        "severity": "HIGH",
                        "message": "AST on added line",
                        "line": 8,
                    },
                    {
                        "rule_id": "AST002",
                        "file": str(changed_file),
                        "severity": "LOW",
                        "message": "AST on unchanged line",
                        "line": 12,
                    },
                    {
                        "rule_id": "AST001",
                        "file": str(unchanged_file),
                        "severity": "HIGH",
                        "message": "AST in untouched file",
                        "line": 8,
                    },
                ],
                "errors": [],
            }

            report = run_static_analysis(
                temp_dir,
                changed_lines_by_file={"app/changed.py": {5, 8}},
            )

            self.assertEqual(report["total_findings"], 2)
            self.assertEqual(
                [(f["source"], f["file"], f["line"], f["message"]) for f in report["findings"]],
                [
                    ("Semgrep", "app/changed.py", 5, "Semgrep on added line"),
                    ("Python AST", "app/changed.py", 8, "AST on added line"),
                ],
            )

            empty_map_report = run_static_analysis(temp_dir, changed_lines_by_file={})
            self.assertEqual(empty_map_report["total_findings"], 0)
            self.assertEqual(empty_map_report["findings"], [])

    @patch("app.services.static_analysis_service.run_ast_analysis")
    @patch("app.services.static_analysis_service.run_semgrep")
    def test_run_static_analysis_deduplicates_findings(self, mock_semgrep, mock_ast):
        with tempfile.TemporaryDirectory() as temp_dir:
            target_file = Path(temp_dir) / "app" / "service.py"

            mock_semgrep.return_value = {
                "findings": [
                    {
                        "check_id": "semgrep.eval",
                        "path": str(target_file),
                        "extra": {"severity": "ERROR", "message": "Use of eval()"},
                        "start": {"line": 14},
                    }
                ],
                "errors": [],
            }
            mock_ast.return_value = {
                "findings": [
                    {
                        "rule_id": "AST001",
                        "file": r"app\service.py",
                        "severity": "HIGH",
                        "message": "Use of eval()",
                        "line": 14,
                    }
                ],
                "errors": [],
            }

            report_unfiltered = run_static_analysis(temp_dir)
            self.assertEqual(report_unfiltered["total_findings"], 1)
            self.assertEqual(report_unfiltered["findings"][0]["file"], "app/service.py")

            report_filtered = run_static_analysis(
                temp_dir,
                changed_lines_by_file={"app/service.py": {14}},
            )
            self.assertEqual(report_filtered["total_findings"], 1)
            self.assertEqual(report_filtered["findings"][0]["source"], "Semgrep")


if __name__ == "__main__":
    unittest.main(verbosity=2)
