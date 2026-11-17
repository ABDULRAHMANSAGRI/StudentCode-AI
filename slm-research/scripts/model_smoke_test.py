
import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

from ollama import Client

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_FILE = PROJECT_ROOT / "evaluation" / "baseline_results.jsonl"
RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)

host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
model = os.getenv("LOCAL_MODEL", "qwen2.5-coder:1.5b")
client = Client(host=host)

code = """
def find_duplicates(items):
    duplicates = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j]:
                if items[i] not in duplicates:
                    duplicates.append(items[i])
    return duplicates
"""

prompt = f"""
You are evaluating Python performance profiling capability.

Analyze this code:
{code}

Return:
1. Likely performance bottleneck.
2. Evidence from the code.
3. Time-complexity analysis.
4. A more efficient implementation.
5. Any assumptions or uncertainties.

Do not invent profiler measurements. Distinguish static analysis
from measured profiling evidence.
"""

start = time.perf_counter()

response = client.chat(
    model=model,
    messages=[{"role": "user", "content": prompt}],
    options={"temperature": 0.0},
)

elapsed = time.perf_counter() - start
answer = response["message"]["content"]

result = {
    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "python_version": platform.python_version(),
    "platform": platform.platform(),
    "model_tag": model,
    "task": "python_performance_diagnosis",
    "latency_seconds": round(elapsed, 3),
    "response": answer,
}

with RESULTS_FILE.open("a", encoding="utf-8") as f:
    f.write(json.dumps(result, ensure_ascii=False) + "\n")

print("Model:", model)
print("Task: Python performance diagnosis")
print("Latency:", round(elapsed, 3), "seconds")
print("\nModel response:\n")
print(answer)
print("\nResults saved to:", RESULTS_FILE)
