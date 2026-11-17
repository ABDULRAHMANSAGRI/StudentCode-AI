import json
from collections import Counter

path = "data/cleaned_review/needs_manual_review.jsonl"

reasons = Counter()
sources = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        x = json.loads(line)

        missing = x.get("missing_fields", [])
        conflicts = x.get("conflicting_fields", [])

        if missing:
            reasons["Missing expected-output fields"] += 1

        if conflicts:
            reasons["Conflicting donor fields"] += 1

        if x.get("distinct_content_versions", 0) > 1:
            reasons["ID collision"] += 1

        sources[x.get("source", "unknown")] += 1

print("\nREVIEW REASONS")
for k, v in reasons.most_common():
    print(f"{k}: {v}")

print("\nRECORDS BY SOURCE")
for k, v in sources.most_common():
    print(f"{k}: {v}")