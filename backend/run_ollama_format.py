
from app.services.ollama_service import generate_ai_response

prompt = """
You are a code review assistant.

Return exactly this JSON structure:

{
    "findings": [
        {
            "title": "Issue title",
            "severity": "HIGH",
            "category": "Security",
            "file": "example.py",
            "line": 5,
            "description": "Issue description",
            "suggestion": "How to fix it"
        }
    ]
}

For this test, return an empty findings list.

Return only JSON. Do not include any other fields.
"""

response = generate_ai_response(prompt)

print("\n===== MODEL FORMAT TEST =====")
print(response)
