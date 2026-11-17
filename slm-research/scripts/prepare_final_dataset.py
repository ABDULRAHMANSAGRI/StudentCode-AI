
import json
import hashlib
import random
from pathlib import Path
from collections import defaultdict, Counter
from jsonschema import Draft202012Validator

ROOT = Path.cwd()
SCHEMA = ROOT / "configs" / "dataset_schema.json"
OUT = ROOT / "data" / "final_dataset"

INPUTS = [
    ("existing", ROOT / "data/cleaned_review/clean_candidates_pending_technical_review.jsonl"),
    ("track_c", ROOT / "data/final_track_c/track_c_candidates.jsonl"),
    ("track_d", ROOT / "data/final_track_d/track_d_candidates.jsonl"),
]

FIELDS = (
    "summary", "findings", "evidence", "likely_causes",
    "recommendations", "tradeoffs", "validation_steps",
    "uncertainty", "readiness"
)


def read_jsonl(path):
    rows = []
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def missing(value):
    return value is None or value == "" or value == []


def fingerprint(record):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def main():
    if not SCHEMA.exists():
        raise SystemExit(f"Missing schema: {SCHEMA}")

    for _, path in INPUTS:
        if not path.exists():
            raise SystemExit(f"Missing input: {path}")

    OUT.mkdir(parents=True, exist_ok=True)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8-sig"))
    validator = Draft202012Validator(schema)

    candidates = []
    source_counts = {}

    for track, path in INPUTS:
        rows = read_jsonl(path)
        source_counts[track] = len(rows)

        for row in rows:
            if track == "existing" and isinstance(row.get("record"), dict):
                record = row["record"]
                source = row.get("source", "existing")
            else:
                record = row
                source = str(path.relative_to(ROOT))

            candidates.append({
                "track": track,
                "source": source,
                "record": record
            })

    # Exact duplicate detection and ID collision detection.
    seen = set()
    unique = []
    exact_duplicates = []
    by_id = defaultdict(list)

    for item in candidates:
        record = item["record"]
        fp = fingerprint(record)
        rid = str(record.get("id", "")).strip()

        if fp in seen:
            exact_duplicates.append({
                "id": rid,
                "track": item["track"],
                "source": item["source"]
            })
            continue

        seen.add(fp)
        unique.append(item)

        if rid:
            by_id[rid].append(item)

    collision_ids = {
        rid for rid, items in by_id.items()
        if len({fingerprint(x["record"]) for x in items}) > 1
    }

    eligible = []
    excluded = []
    reason_counts = Counter()

    for item in unique:
        record = item["record"]
        reasons = []
        rid = str(record.get("id", "")).strip()

        if not rid:
            reasons.append("missing_id")

        if rid in collision_ids:
            reasons.append("id_collision")

        errors = list(validator.iter_errors(record))
        if errors:
            reasons.append("schema_invalid")

        output = record.get("expected_output")
        if not isinstance(output, dict):
            output = {}
            reasons.append("expected_output_not_object")

        for field in FIELDS:
            if missing(output.get(field)):
                reasons.append("missing_" + field)

        inp = record.get("input")
        if not isinstance(inp, dict):
            reasons.append("input_not_object")
        else:
            if not isinstance(inp.get("context"), dict) or not inp["context"]:
                reasons.append("context_missing")
            if not isinstance(inp.get("evidence"), list) or not inp["evidence"]:
                reasons.append("evidence_missing")

        if reasons:
            for reason in set(reasons):
                reason_counts[reason] += 1

            excluded.append({
                "track": item["track"],
                "source": item["source"],
                "id": rid,
                "reasons": sorted(set(reasons)),
                "record": record
            })
        else:
            eligible.append(item)

    # Deterministic 80/10/10 split.
    random.Random(20261103).shuffle(eligible)

    n = len(eligible)
    train_end = int(n * 0.8)
    val_end = train_end + int(n * 0.1)

    splits = {
        "training_candidates.jsonl": eligible[:train_end],
        "validation_candidates.jsonl": eligible[train_end:val_end],
        "test_candidates.jsonl": eligible[val_end:]
    }

    for filename, items in splits.items():
        write_jsonl(
            OUT / filename,
            [{
                "track": x["track"],
                "source": x["source"],
                "record": x["record"],
                "dataset_status": "candidate_pending_technical_review"
            } for x in items]
        )

    write_jsonl(OUT / "excluded_records.jsonl", excluded)
    write_jsonl(OUT / "exact_duplicates.jsonl", exact_duplicates)

    write_jsonl(
        OUT / "duplicate_conflicts.jsonl",
        [
            {
                "id": rid,
                "versions": [
                    {
                        "track": x["track"],
                        "source": x["source"],
                        "record": x["record"]
                    }
                    for x in items
                ]
            }
            for rid, items in by_id.items()
            if rid in collision_ids
        ]
    )

    report = {
        "input_counts_by_track": source_counts,
        "total_input_candidates": len(candidates),
        "unique_exact_candidates": len(unique),
        "exact_duplicates": len(exact_duplicates),
        "distinct_id_collisions": len(collision_ids),
        "eligible_candidate_count": n,
        "split_counts": {
            "training": len(splits["training_candidates.jsonl"]),
            "validation": len(splits["validation_candidates.jsonl"]),
            "test": len(splits["test_candidates.jsonl"])
        },
        "excluded_count": len(excluded),
        "exclusion_reasons": dict(reason_counts),
        "split_seed": 20261103,
        "important": (
            "Candidate splits only. Not technically approved or training-ready. "
            "Synthetic examples remain labelled synthetic."
        )
    }

    (OUT / "dataset_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )

    print("\nFINAL DATASET PREPARATION COMPLETE")
    print(json.dumps(report, indent=2))
    print(f"\nOutput: {OUT.relative_to(ROOT)}")
    print("Original files were not modified.")
    print("No training approval was granted.")


if __name__ == "__main__":
    main()
