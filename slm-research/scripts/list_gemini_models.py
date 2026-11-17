
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=True)

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

print("Available Gemini models:")

for model in client.models.list():
    if "generateContent" in (model.supported_actions or []):
        print(model.name)
