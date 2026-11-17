import json
from collections import defaultdict, Counter

path = "data/consolidation_review_v2/combined_unique_task_candidates.jsonl"

rows = []

with open(path, "r", encoding="utf-8") as file:
    for line in file:
        if line.strip():
            rows.append(json.loads(line))

missing = defaultdict(Counter)
samples = defaultdict(list)

fields = [
    "findings",
    "likely_causes",
    "recommendations",
    "validation_steps",
    "summary"
]

for item in rows:
    record = item.get("record", {})
    output = record.get("expected_output", {})

    if not isinstance(output, dict):
        output = {}

    track = item.get("track", "unknown")

    for field in fields:
        if not output.get(field):
            missing[track][field] += 1

    if len(samples[track]) < 2:
        samples[track].append({
            "id": record.get("id"),
            "task": record.get("task"),
            "category": record.get("category"),
            "instruction": record.get("instruction")
        })

print("\nMISSING FIELDS BY TRACK")
print("=" * 50)

for track, counts in missing.items():
    print(f"\n{track}")
    for field, count in counts.items():
        print(f"  {field}: {count}")

print("\nSAMPLE RECORDS")
print("=" * 50)

for track, examples in samples.items():
    print(f"\n{track}")
    for example in examples:
        print(json.dumps(example, indent=2))