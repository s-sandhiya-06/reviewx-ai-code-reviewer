from pathlib import Path
from app.services.review_pipeline_service import run_complete_review

sample_code = """
user_input = input("Enter username: ")
query = "SELECT * FROM users WHERE name = '" + user_input + "'"
"""

target_path = str(Path("app").resolve())

result = run_complete_review(sample_code, target_path)

print("\n===== REVIEWX COMPLETE REVIEW =====")
print("Static findings:", result["static_findings"])
print("AI findings:", result["ai_findings"])
print("Total findings:", result["total_findings"])

print("\nFindings:")
for finding in result["findings"]:
    print(finding)