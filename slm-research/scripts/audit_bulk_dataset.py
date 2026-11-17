
import json
import hashlib
from pathlib import Path
from collections import Counter

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]

SCHEMA_PATH = ROOT / "configs/dataset_schema.json"
MERGED_PATH = ROOT / "data/staging/merged_performance_django_candidates_v2.jsonl"
CANDIDATE_PATH = ROOT / "data/raw/performance_dataset_candidates.jsonl"

REPORT_PATH = ROOT / "reports/bulk_dataset_audit.json"


def load_jsonl(path):
    records = []
    errors = []

    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except Exception as exc:
                errors.append({
                    "line": line_number,
                    "error": str(exc),
                })

    return records, errors


def fingerprint(value):
    raw = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def normalized_text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.lower().split())


def main():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)

    merged, merged_errors = load_jsonl(MERGED_PATH)
    candidates, candidate_errors = load_jsonl(CANDIDATE_PATH)

    candidate_ids = {
        record.get("id")
        for record in candidates
        if record.get("id")
    }

    merged_ids = [
        record.get("id")
        for record in merged
        if record.get("id")
    ]

    id_overlaps = candidate_ids.intersection(merged_ids)

    schema_errors = []
    category_counts = Counter()
    task_counts = Counter()
    prompt_hashes = Counter()
    code_hashes = Counter()
    record_hashes = Counter()

    missing_instruction = 0
    missing_code = 0
    missing_expected_output = 0
    missing_evidence = 0
    missing_source_refs = 0

    for index, record in enumerate(merged):
        category_counts[record.get("category", "missing")] += 1
        task_counts[record.get("task", "missing")] += 1

        errors = list(validator.iter_errors(record))

        if errors:
            schema_errors.append({
                "index": index,
                "id": record.get("id"),
                "errors": [
                    {
                        "path": list(error.absolute_path),
                        "message": error.message,
                    }
                    for error in errors
                ],
            })

        record_hashes[fingerprint(record)] += 1

        instruction = normalized_text(record.get("instruction"))
        prompt_hashes[fingerprint(instruction)] += 1

        input_data = record.get("input")
        if not isinstance(input_data, dict):
            input_data = {}

        code = normalized_text(input_data.get("code"))
        if code:
            code_hashes[fingerprint(code)] += 1
        else:
            missing_code += 1

        if not instruction:
            missing_instruction += 1

        if not record.get("expected_output"):
            missing_expected_output += 1

        if not input_data.get("evidence"):
            missing_evidence += 1

        if not any(
            evidence.get("artifact_ref")
            for evidence in input_data.get("evidence", [])
            if isinstance(evidence, dict)
        ):
            missing_source_refs += 1

    duplicate_record_groups = sum(
        count - 1 for count in record_hashes.values() if count > 1
    )

    duplicate_prompt_groups = sum(
        count - 1 for count in prompt_hashes.values() if count > 1
    )

    duplicate_code_groups = sum(
        count - 1 for count in code_hashes.values() if count > 1
    )

    report = {
        "merged_total": len(merged),
        "candidate_total": len(candidates),
        "merged_json_errors": merged_errors,
        "candidate_json_errors": candidate_errors,
        "schema_valid": len(merged) - len(schema_errors),
        "schema_invalid": len(schema_errors),
        "schema_error_details": schema_errors,
        "candidate_id_overlaps": len(id_overlaps),
        "overlapping_ids": sorted(id_overlaps),
        "duplicate_complete_records": duplicate_record_groups,
        "duplicate_prompts": duplicate_prompt_groups,
        "duplicate_code_samples": duplicate_code_groups,
        "missing_instruction": missing_instruction,
        "missing_code": missing_code,
        "missing_expected_output": missing_expected_output,
        "missing_evidence": missing_evidence,
        "missing_source_references": missing_source_refs,
        "category_counts": dict(category_counts),
        "task_counts": dict(task_counts),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n========== BULK DATASET AUDIT ==========")
    print("Merged records:", len(merged))
    print("Existing candidates:", len(candidates))
    print("Schema valid:", report["schema_valid"])
    print("Schema invalid:", report["schema_invalid"])
    print("Candidate ID overlaps:", len(id_overlaps))
    print("Duplicate complete records:", duplicate_record_groups)
    print("Duplicate prompts:", duplicate_prompt_groups)
    print("Duplicate code samples:", duplicate_code_groups)
    print("Missing instructions:", missing_instruction)
    print("Missing code:", missing_code)
    print("Missing expected outputs:", missing_expected_output)
    print("Missing evidence:", missing_evidence)
    print("Missing source references:", missing_source_refs)

    print("\nCATEGORY COUNTS:")
    for key, value in category_counts.items():
        print(f"{key}: {value}")

    print("\nTASK COUNTS:")
    for key, value in task_counts.items():
        print(f"{key}: {value}")

    print("\nFull report:", REPORT_PATH.relative_to(ROOT))
    print("Original datasets were not modified.")


if __name__ == "__main__":
    main()
