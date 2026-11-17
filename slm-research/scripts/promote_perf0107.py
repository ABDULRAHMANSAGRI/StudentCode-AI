
import csv
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]

STAGING = ROOT / "data/staging/PERF-0107.json"
SCHEMA = ROOT / "configs/dataset_schema.json"
CANDIDATES = ROOT / "data/raw/performance_dataset_candidates.jsonl"
MANIFEST = ROOT / "data/raw/dataset_manifest.csv"

RECORD_ID = "PERF-0107"


def main():
    record = json.loads(STAGING.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    Draft202012Validator(schema).validate(record)

    if record["id"] != RECORD_ID:
        raise ValueError("Unexpected record ID.")

    existing = CANDIDATES.read_text(encoding="utf-8")

    if any(
        json.loads(line).get("id") == RECORD_ID
        for line in existing.splitlines()
        if line.strip()
    ):
        raise ValueError("Record already exists in candidate JSONL.")

    with MANIFEST.open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.reader(file))

    if any(row and row[0] == RECORD_ID for row in rows):
        raise ValueError("Record already exists in manifest.")

    with CANDIDATES.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")

    with MANIFEST.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            RECORD_ID,
            record["category"],
            "measured",
            "django_n_plus_one_diagnosis",
            "pending_review",
        ])

    print("Schema validation: PASS")
    print("Candidate JSONL: updated")
    print("Manifest: updated")
    print(f"Record promoted: {RECORD_ID}")
    print("Training approval: PENDING")


if __name__ == "__main__":
    main()
