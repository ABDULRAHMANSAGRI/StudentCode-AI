
#!/usr/bin/env python3
import json
import hashlib
import csv
from pathlib import Path
from collections import defaultdict

ROOT = Path.cwd()
DATA = ROOT / "data"
OUT = DATA / "cleaned_review"

TARGETS = [
    DATA / "staging" / "merged_performance_django_candidates_v2.jsonl",
    DATA / "staging" / "python_docs_bulk_001" / "candidates.jsonl",
    DATA / "staging" / "python_docs_bulk_001" / "generation_errors.jsonl",
    DATA / "raw" / "performance_dataset_candidates.jsonl",
    DATA / "raw" / "legacy_dataset" / "starter_training.jsonl",
    DATA / "raw" / "legacy_dataset" / "python_performance.jsonl",
]

FIELDS = (
    "summary", "findings", "evidence", "likely_causes",
    "recommendations", "tradeoffs", "validation_steps",
    "uncertainty", "readiness"
)
IDENTITY_FIELDS = ("task", "category", "instruction", "input")


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")
    )


def identity(record):
    content = {k: record.get(k) for k in IDENTITY_FIELDS}
    return hashlib.sha256(canonical(content).encode()).hexdigest()


def missing(value):
    return value is None or value == "" or value == []


def read_records(path):
    records = []
    with path.open(encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if isinstance(record, dict):
                    records.append({
                        "record": record,
                        "source": str(path.relative_to(ROOT)),
                        "line": line_no
                    })
            except json.JSONDecodeError:
                print(f"Invalid JSON: {path}, line {line_no}")
    return records


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    files = [p for p in TARGETS if p.exists()]
    if not files:
        raise SystemExit("No source files found. Run from project root.")

    loaded = []
    for path in files:
        loaded.extend(read_records(path))

    by_id = defaultdict(list)
    for item in loaded:
        rid = str(item["record"].get("id", "")).strip()
        if rid:
            by_id[rid].append(item)

    # Remove exact duplicates from the working copy only.
    seen = set()
    unique = []
    duplicates = []

    for item in loaded:
        rec = item["record"]
        digest = hashlib.sha256(canonical(rec).encode()).hexdigest()

        if digest in seen:
            duplicates.append({
                "id": rec.get("id"),
                "source": item["source"],
                "line": item["line"]
            })
        else:
            seen.add(digest)
            unique.append(item)

    recovered = []
    manual = []
    clean = []
    collision_report = []

    for item in unique:
        original = item["record"]
        rid = str(original.get("id", "")).strip()
        candidate = json.loads(json.dumps(original))

        output = candidate.get("expected_output")
        if not isinstance(output, dict):
            output = {}
            candidate["expected_output"] = output

        versions = by_id.get(rid, [])
        same_identity = [
            x for x in versions
            if identity(x["record"]) == identity(original)
        ]

        identities = {identity(x["record"]) for x in versions}
        conflicts = []
        filled = []

        # Recover only from an identical input/task version.
        for field in FIELDS:
            if not missing(output.get(field)):
                continue

            donor_values = {}
            for donor in same_identity:
                donor_output = donor["record"].get("expected_output")
                if not isinstance(donor_output, dict):
                    continue

                value = donor_output.get(field)
                if not missing(value):
                    donor_values.setdefault(canonical(value), value)

            if len(donor_values) == 1:
                value = next(iter(donor_values.values()))
                output[field] = value
                filled.append(field)
            elif len(donor_values) > 1:
                conflicts.append(field)

        missing_fields = [
            field for field in FIELDS
            if missing(output.get(field))
        ]

        entry = {
            "record": candidate,
            "original_id": rid,
            "source": item["source"],
            "source_line": item["line"],
            "recovered_fields": filled,
            "conflicting_fields": conflicts,
            "missing_fields": missing_fields,
            "same_id_versions": len(versions),
            "distinct_content_versions": len(identities)
        }

        if filled:
            recovered.append(entry)

        if missing_fields or conflicts or len(identities) > 1:
            manual.append(entry)
        else:
            clean.append({
                "record": candidate,
                "source": item["source"],
                "source_line": item["line"],
                "status": "candidate_requires_technical_review"
            })

        if len(identities) > 1:
            collision_report.append({
                "id": rid,
                "source": item["source"],
                "line": item["line"],
                "versions": len(versions),
                "distinct_content_versions": len(identities)
            })

    write_jsonl(OUT / "recovered_candidate_records.jsonl", recovered)
    write_jsonl(OUT / "needs_manual_review.jsonl", manual)
    write_jsonl(OUT / "clean_candidates_pending_technical_review.jsonl", clean)
    write_jsonl(OUT / "exact_duplicates.jsonl", duplicates)

    with (OUT / "id_collisions.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=[
                "id", "source", "line",
                "versions", "distinct_content_versions"
            ]
        )
        writer.writeheader()
        writer.writerows(collision_report)

    summary = {
        "source_files_read": [str(x.relative_to(ROOT)) for x in files],
        "records_read": len(loaded),
        "unique_exact_records": len(unique),
        "exact_duplicates": len(duplicates),
        "records_with_fields_recovered": len(recovered),
        "records_needing_manual_review": len(manual),
        "records_without_missing_fields_or_id_collision": len(clean),
        "id_collision_rows": len(collision_report),
        "note": (
            "Automated recovery only from identical source examples. "
            "No technical correctness or training approval is granted."
        )
    }

    (OUT / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    print("\nCLEANUP COMPLETE")
    print(json.dumps(summary, indent=2))
    print(f"\nOutput: {OUT.relative_to(ROOT)}")
    print("Original files were not modified.")


if __name__ == "__main__":
    main()
