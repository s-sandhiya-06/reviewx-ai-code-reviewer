import httpx

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama3.2:3b"

def generate_ai_response(prompt: str):
    print("\nPrompt starts with:", prompt[:1000])
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "format": "json"
    }
    print("\nModel:", MODEL_NAME)

    try:
        response = httpx.post(
            OLLAMA_URL,
            json=payload,
            timeout=180
        )

        response.raise_for_status()

        result = response.json()

        return result["response"]

    except httpx.TimeoutException:
        raise RuntimeError("Ollama request timed out")

    except httpx.HTTPError as e:
        raise RuntimeError(f"Ollama API error: {e}")