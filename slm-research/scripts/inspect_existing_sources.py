import json
from collections import defaultdict, Counter

path = "data/consolidation_review_v2/combined_unique_task_candidates.jsonl"

source_stats = defaultdict(Counter)
id_sources = defaultdict(list)

with open(path, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        item = json.loads(line)
        record = item.get("record", {})
        source = item.get("source", "unknown")
        output = record.get("expected_output")

        if not isinstance(output, dict):
            output = {}

        for field in [
            "summary",
            "findings",
            "likely_causes",
            "recommendations",
            "validation_steps"
        ]:
            if not output.get(field):
                source_stats[source][field] += 1

        rid = record.get("id")
        if rid:
            id_sources[rid].append(source)

print("\nMISSING FIELDS BY SOURCE FILE")
print("=" * 60)

for source, counts in source_stats.items():
    total = sum(counts.values())
    if total:
        print(f"\nSOURCE: {source}")
        print("Missing:", dict(counts))

print("\nDUPLICATE IDs ACROSS SOURCE FILES")
print("=" * 60)

for rid, sources in id_sources.items():
    if len(sources) > 1:
        print(rid, "->", sources)