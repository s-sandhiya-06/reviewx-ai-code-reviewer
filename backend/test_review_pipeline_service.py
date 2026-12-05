
import unittest
from unittest.mock import patch

from app.services.review_pipeline_service import run_complete_review


class TestReviewPipeline(unittest.TestCase):

    @patch("app.services.review_pipeline_service.verify_findings")
    @patch("app.services.review_pipeline_service.validate_findings")
    @patch("app.services.review_pipeline_service.review_code")
    @patch("app.services.review_pipeline_service.run_static_analysis")
    def test_pipeline_keeps_only_verified_ai_findings(
        self,
        mock_static,
        mock_review,
        mock_validate,
        mock_verify
    ):
        mock_static.return_value = {
            "findings": [{"title": "Static Issue"}]
        }

        mock_review.return_value = {"findings": []}

        mock_validate.return_value = {
            "findings": [
                {"title": "AI Finding 1"},
                {"title": "AI Finding 2"}
            ],
            "total_findings": 2
        }

        mock_verify.return_value = [1]

        result = run_complete_review("sample diff", "sample/path")

        self.assertEqual(result["static_findings"], 1)
        self.assertEqual(result["ai_findings"], 1)
        self.assertEqual(result["total_findings"], 2)

        self.assertEqual(
            [f["title"] for f in result["findings"]],
            ["Static Issue", "AI Finding 2"]
        )

    @patch("app.services.review_pipeline_service.verify_findings")
    @patch("app.services.review_pipeline_service.validate_findings")
    @patch("app.services.review_pipeline_service.review_code")
    @patch("app.services.review_pipeline_service.run_static_analysis")
    def test_pipeline_preserves_static_findings_when_ai_rejects_all(
        self,
        mock_static,
        mock_review,
        mock_validate,
        mock_verify
    ):
        mock_static.return_value = {
            "findings": [{"title": "Static Issue"}]
        }

        mock_review.return_value = {"findings": []}

        mock_validate.return_value = {
            "findings": [{"title": "False Positive"}],
            "total_findings": 1
        }

        mock_verify.return_value = []

        result = run_complete_review("sample diff", "sample/path")

        self.assertEqual(result["static_findings"], 1)
        self.assertEqual(result["ai_findings"], 0)
        self.assertEqual(result["total_findings"], 1)
        self.assertEqual(
            result["findings"],
            [{"title": "Static Issue"}]
        )

    @patch("app.services.review_pipeline_service.verify_findings")
    @patch("app.services.review_pipeline_service.validate_findings")
    @patch("app.services.review_pipeline_service.review_code")
    @patch("app.services.review_pipeline_service.run_static_analysis")
    def test_pipeline_preserves_static_findings_when_ai_review_fails(
        self,
        mock_static,
        mock_review,
        mock_validate,
        mock_verify
    ):
        mock_static.return_value = {
            "findings": [{"title": "Static Issue"}]
        }

        mock_review.side_effect = ValueError("AI returned invalid JSON")

        result = run_complete_review("sample diff", "sample/path")

        self.assertEqual(result["static_findings"], 1)
        self.assertEqual(result["ai_findings"], 0)
        self.assertEqual(result["total_findings"], 1)
        self.assertEqual(
            result["findings"],
            [{"title": "Static Issue"}]
        )
        self.assertEqual(
            [f for f in result["findings"] if f.get("title") != "Static Issue"],
            []
        )
        mock_validate.assert_not_called()
        mock_verify.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
