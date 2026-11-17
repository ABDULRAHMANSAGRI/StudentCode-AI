
import csv
import json
import statistics
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "benchmarks"
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
CANDIDATE_PATH = ROOT / "data" / "raw" / "performance_dataset_candidates.jsonl"
MANIFEST_PATH = ROOT / "data" / "raw" / "dataset_manifest.csv"

RECORD_PATH = OUTPUT_DIR / "PERF-0105.json"
RAW_PATH = OUTPUT_DIR / "PERF-0105_raw.csv"

RECORD_ID = "PERF-0105"
SIZES = [1000, 5000, 10000]
REPETITIONS = 5


def load_raw_measurements():
    """Reuse the measurements from the previous successful benchmark run."""

    if not RAW_PATH.exists():
        raise FileNotFoundError(
            f"Raw measurements not found: {RAW_PATH}"
        )

    with RAW_PATH.open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    required_columns = {
        "size",
        "repetition",
        "wall_seconds",
        "current_bytes",
        "peak_bytes",
    }

    if not rows or not required_columns.issubset(rows[0].keys()):
        raise ValueError("Raw CSV is empty or has an invalid structure.")

    for row in rows:
        row["size"] = int(row["size"])
        row["repetition"] = int(row["repetition"])
        row["wall_seconds"] = float(row["wall_seconds"])
        row["current_bytes"] = int(row["current_bytes"])
        row["peak_bytes"] = int(row["peak_bytes"])

    expected_pairs = {
        (size, repetition)
        for size in SIZES
        for repetition in range(1, REPETITIONS + 1)
    }

    actual_pairs = {
        (row["size"], row["repetition"])
        for row in rows
    }

    if len(rows) != 15 or actual_pairs != expected_pairs:
        raise ValueError(
            "Expected exactly 15 unique measurements: "
            "5 repetitions for each of 3 input sizes."
        )

    return rows


def calculate_medians(rows):
    medians = {}

    for size in SIZES:
        selected = [row for row in rows if row["size"] == size]

        medians[str(size)] = {
            "wall_seconds": statistics.median(
                row["wall_seconds"] for row in selected
            ),
            "current_bytes": statistics.median(
                row["current_bytes"] for row in selected
            ),
            "peak_bytes": statistics.median(
                row["peak_bytes"] for row in selected
            ),
        }

    return medians


def build_record(medians):
    return {
        "id": RECORD_ID,
        "task": "interpret_evidence",
        "category": "performance_evidence",
        "instruction": (
            "Interpret Python memory profiling evidence for a synthetic "
            "data-processing workload. Distinguish current traced memory "
            "from peak traced memory and do not treat traced allocations "
            "as total process RSS."
        ),
        "input": {
            "code": (
                "payload = build_payload(size)\n"
                "result = summarize_payload(payload)"
            ),
            "context": {
                "environment": "Windows 11, Python 3.14.6",
                "workload": "Synthetic in-memory student records",
                "sizes": SIZES,
                "repetitions_per_size": REPETITIONS,
                "measurement_tool": "tracemalloc",
                "timing_tool": "time.perf_counter",
            },
            "evidence": [
                {
                    "type": "memory_profile",
                    "description": (
                        "Median current and peak traced Python allocations "
                        "over five repetitions at each input size."
                    ),
                    "data": medians,
                    "measurement_status": "measured",
                    "artifact_ref": "data/benchmarks/PERF-0105_raw.csv",
                },
                {
                    "type": "methodology",
                    "description": (
                        "Python tracemalloc measurements. These do not "
                        "represent total process RSS."
                    ),
                    "data": {
                        "method": "tracemalloc.get_traced_memory",
                        "metrics": [
                            "current_traced_bytes",
                            "peak_traced_bytes",
                        ],
                        "repetitions": REPETITIONS,
                    },
                    "measurement_status": "documented",
                    "artifact_ref": "scripts/profile_memory.py",
                },
            ],
        },
        "expected_output": {
            "summary": (
                "Interpret the workload's traced Python memory usage "
                "across the three input sizes."
            ),
            "findings": [],
            "evidence": [],
            "likely_causes": [],
            "recommendations": [],
            "tradeoffs": [],
            "validation_steps": [
                {
                    "test": "Repeat the experiment in the same Python environment.",
                    "success_criterion": (
                        "All repetitions complete and correctness assertions pass."
                    ),
                },
                {
                    "test": "Compare raw measurements across input sizes.",
                    "success_criterion": (
                        "Median current and peak traced memory values are "
                        "recorded for all three sizes."
                    ),
                },
                {
                    "test": "Measure process RSS separately if total process memory is required.",
                    "success_criterion": (
                        "RSS measurements are distinguished from tracemalloc measurements."
                    ),
                },
            ],
            "uncertainty": [
                (
                    "Synthetic workload; results may not represent "
                    "a real Django application."
                ),
                (
                    "tracemalloc does not measure all native allocations "
                    "or total process RSS."
                ),
            ],
            "readiness": {
                "status": "not_assessed",
                "reasons": [
                    (
                        "Synthetic memory profiling evidence; "
                        "no deployment assessment."
                    )
                ],
            },
        },
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if RECORD_PATH.exists():
        raise FileExistsError(
            f"{RECORD_ID} JSON already exists. Inspect it before proceeding."
        )

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(SCHEMA_PATH)

    if not CANDIDATE_PATH.exists():
        raise FileNotFoundError(CANDIDATE_PATH)

    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(MANIFEST_PATH)

    existing_candidates = CANDIDATE_PATH.read_text(encoding="utf-8")

    if RECORD_ID in existing_candidates:
        raise ValueError(
            f"{RECORD_ID} already exists in the candidate JSONL."
        )

    with MANIFEST_PATH.open("r", newline="", encoding="utf-8") as file:
        manifest_rows = list(csv.reader(file))

    if any(row and row[0] == RECORD_ID for row in manifest_rows):
        raise ValueError(
            f"{RECORD_ID} already exists in the manifest."
        )

    print("Loading existing PERF-0105 raw measurements...")
    rows = load_raw_measurements()
    medians = calculate_medians(rows)

    record = build_record(medians)

    schema = json.loads(
        SCHEMA_PATH.read_text(encoding="utf-8")
    )

    Draft202012Validator(schema).validate(record)

    print("Schema validation: PASS (PERF-0105)")

    # Save the validated individual record.
    RECORD_PATH.write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )

    # Append the validated record to candidate JSONL.
    with CANDIDATE_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")

    # Append one manifest entry.
    with MANIFEST_PATH.open(
        "a", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            RECORD_ID,
            "performance_evidence",
            "measured",
            "synthetic_memory_profiling",
            "pending_review",
        ])

    print("\nPERF-0105 completed successfully.")
    print(f"Record: {RECORD_PATH.relative_to(ROOT)}")
    print(f"Raw CSV: {RAW_PATH.relative_to(ROOT)}")
    print(
        f"Candidate JSONL: "
        f"{CANDIDATE_PATH.relative_to(ROOT)}"
    )
    print(
        f"Manifest: {MANIFEST_PATH.relative_to(ROOT)}"
    )

    print("\nMedian results:")

    for size, values in medians.items():
        print(
            f"Size={size}: "
            f"current={values['current_bytes']:,.0f} bytes, "
            f"peak={values['peak_bytes']:,.0f} bytes, "
            f"time={values['wall_seconds']:.6f}s"
        )


if __name__ == "__main__":
    main()
