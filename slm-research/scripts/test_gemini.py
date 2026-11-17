
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=True)

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_REVIEW_MODEL", "").replace("gemini/", "")

if not api_key or not model:
    raise SystemExit("Gemini API key or model missing.")

client = genai.Client(api_key=api_key)

print("Testing model:", model)

try:
    response = client.models.generate_content(
        model=model,
        contents="Reply with exactly: GEMINI CONNECTION SUCCESSFUL"
    )

    print("\nAPI REQUEST SUCCESSFUL")
    print(response.text)

except Exception as error:
    print("\nAPI REQUEST FAILED")
    print(type(error).__name__)
    print(str(error)[:1500])
