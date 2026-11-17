
import csv
import json
import statistics
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]

RECORD_ID = "PERF-0108"
RECORD_PATH = ROOT / "data/benchmarks/PERF-0108.json"
RAW_PATH = ROOT / "data/benchmarks/PERF-0108_raw.csv"
SCHEMA_PATH = ROOT / "configs/dataset_schema.json"
CANDIDATES = ROOT / "data/raw/performance_dataset_candidates.jsonl"
MANIFEST = ROOT / "data/raw/dataset_manifest.csv"


def main():
    for path in (RECORD_PATH, RAW_PATH, SCHEMA_PATH,
                 CANDIDATES, MANIFEST):
        if not path.exists():
            raise FileNotFoundError(path)

    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    Draft202012Validator(schema).validate(record)

    if record["id"] != RECORD_ID:
        raise ValueError("Unexpected record ID.")

    with RAW_PATH.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    expected_approaches = {
        "without_prefetch": 201,
        "with_prefetch": 2,
    }

    if len(rows) != 10:
        raise ValueError(f"Expected 10 measurements, found {len(rows)}.")

    for approach, expected_queries in expected_approaches.items():
        selected = [r for r in rows if r["approach"] == approach]

        if len(selected) != 5:
            raise ValueError(f"Expected five measurements for {approach}.")

        if {int(r["query_count"]) for r in selected} != {expected_queries}:
            raise ValueError(f"Unexpected query counts for {approach}.")

        if any(int(r["returned_students"]) != 200 for r in selected):
            raise ValueError(f"Unexpected student count for {approach}.")

        if any(int(r["returned_course_links"]) != 600 for r in selected):
            raise ValueError(f"Unexpected course-link count for {approach}.")

    summary = record["input"]["evidence"][0]["data"]

    for approach in expected_approaches:
        selected = [r for r in rows if r["approach"] == approach]

        actual_queries = statistics.median(
            int(r["query_count"]) for r in selected
        )
        actual_time = statistics.median(
            float(r["wall_seconds"]) for r in selected
        )

        recorded = summary[approach]

        if actual_queries != recorded["median_query_count"]:
            raise ValueError(f"Query median mismatch: {approach}")

        if abs(actual_time - recorded["median_wall_seconds"]) > 1e-9:
            raise ValueError(f"Timing median mismatch: {approach}")

    candidate_lines = [
        line for line in CANDIDATES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    if any(json.loads(line).get("id") == RECORD_ID
           for line in candidate_lines):
        raise ValueError("PERF-0108 already exists in candidate JSONL.")

    with MANIFEST.open(newline="", encoding="utf-8") as file:
        manifest_rows = list(csv.reader(file))

    if any(row and row[0] == RECORD_ID for row in manifest_rows):
        raise ValueError("PERF-0108 already exists in manifest.")

    with CANDIDATES.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")

    with MANIFEST.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            RECORD_ID,
            record["category"],
            "measured",
            "django_orm_prefetch_related",
            "pending_review",
        ])

    print("Schema validation: PASS")
    print("Raw CSV verification: PASS")
    print("Five repetitions per approach: PASS")
    print("Query counts and medians: PASS")
    print("Candidate JSONL: updated")
    print("Manifest: updated")
    print("Record promoted: PERF-0108")
    print("Training approval: PENDING")


if __name__ == "__main__":
    main()
