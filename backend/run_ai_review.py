from app.services.ai_review_service import review_code, validate_findings

sample_code = """
File: src/main.py
Status: modified

Changes:
@@ -1,2 +1,3 @@
+user_input = input("Enter username: ")
+query = "SELECT * FROM users WHERE name = '" + user_input + "'"
+cursor.execute(query)
"""

ai_result = review_code(sample_code)

print("\nRaw AI findings:")
print(ai_result)

validated_result = validate_findings(ai_result, sample_code)

print("\nValidated AI findings:")
print(validated_result)