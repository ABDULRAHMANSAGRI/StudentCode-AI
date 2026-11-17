
import json
from pathlib import Path

path = Path(
    "data/staging/merged_performance_django_candidates_v2.jsonl"
)

with path.open(encoding="utf-8") as f:
    records = [json.loads(line) for line in f if line.strip()]

print("TOTAL RECORDS:", len(records))

for index in [0, 1, 2, 100, 500, 1000, 2000]:
    if index >= len(records):
        continue

    record = records[index]

    print("\n" + "=" * 70)
    print("RECORD:", index)
    print("ID:", record.get("id"))
    print("CATEGORY:", record.get("category"))
    print("TASK:", record.get("task"))
    print("INSTRUCTION:", record.get("instruction"))

    input_data = record.get("input", {})
    print("INPUT KEYS:", list(input_data.keys()))

    print("CODE:", str(input_data.get("code"))[:700])
    print("CONTEXT:", json.dumps(
        input_data.get("context"), ensure_ascii=False
    )[:1200])

    print("EVIDENCE:", json.dumps(
        input_data.get("evidence"), ensure_ascii=False
    )[:1200])

    print("EXPECTED OUTPUT:", json.dumps(
        record.get("expected_output"), ensure_ascii=False
    )[:1500])
