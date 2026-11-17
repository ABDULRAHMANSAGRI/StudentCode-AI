import json

path = "data/consolidation_review_v2/combined_unique_task_candidates.jsonl"

targets = {"PERF-0001", "PERF-0002"}

with open(path, encoding="utf-8") as f:
    for line in f:
        item = json.loads(line)
        record = item.get("record", {})

        if record.get("id") in targets:
            print("\n" + "=" * 60)
            print("TRACK:", item.get("track"))
            print(json.dumps(record, indent=2, ensure_ascii=False))