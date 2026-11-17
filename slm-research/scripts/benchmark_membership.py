"""Run a local list-vs-set membership benchmark and add one schema-valid candidate.

Run from the repository root with:
    python scripts/benchmark_membership.py

This script uses the existing configs/dataset_schema.json without changing it.
It never invents timings: all timing values are collected on the machine running it.
"""
from __future__ import annotations

import csv
import json
import platform
import statistics
import sys
import timeit
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
CANDIDATES_PATH = ROOT / "data" / "raw" / "performance_dataset_candidates.jsonl"
MANIFEST_PATH = ROOT / "data" / "raw" / "dataset_manifest.csv"
OUTPUT_DIR = ROOT / "data" / "benchmarks"
RECORD_ID = "PERF-0101"
RECORD_PATH = OUTPUT_DIR / f"{RECORD_ID}.json"
RAW_PATH = OUTPUT_DIR / f"{RECORD_ID}_raw.csv"


def main() -> None:
    for path in (SCHEMA_PATH, CANDIDATES_PATH, MANIFEST_PATH):
        if not path.exists():
            raise SystemExit(f"Required project file not found: {path}")
    if RECORD_PATH.exists() or RAW_PATH.exists():
        raise SystemExit(f"Benchmark output already exists: {RECORD_PATH} or {RAW_PATH}")

    candidates = [
        json.loads(line)
        for line in CANDIDATES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if any(row.get("id") == RECORD_ID for row in candidates):
        raise SystemExit(f"{RECORD_ID} already exists in the candidate dataset")

    with MANIFEST_PATH.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        manifest_columns = reader.fieldnames
        manifest_rows = list(reader)
    if not manifest_columns:
        raise SystemExit("Dataset manifest has no header")
    if any(row.get("id") == RECORD_ID for row in manifest_rows):
        raise SystemExit(f"{RECORD_ID} already exists in the manifest")

    sizes = [100, 1_000, 10_000]
    repetitions = 5
    query_count = 100
    raw_rows: list[dict] = []
    evidence_rows: list[dict] = []
    now = datetime.now(timezone.utc).isoformat()

    for size in sizes:
        values = list(range(size))
        value_set = set(values)
        # 50 successful lookups and 50 misses; deterministic generated workload.
        queries = [0, size // 4, size // 2, (3 * size) // 4, size - 1] * 10
        queries += list(range(size, size + 50))
        if len(queries) != query_count:
            raise RuntimeError("Unexpected query count")
        if [q in values for q in queries] != [q in value_set for q in queries]:
            raise RuntimeError(f"Correctness check failed for collection size {size}")

        for method, collection in (("list_membership", values), ("set_membership", value_set)):
            timer = timeit.Timer(lambda c=collection: sum(q in c for q in queries))
            loops, _ = timer.autorange()
            samples = timer.repeat(repeat=repetitions, number=loops)
            per_lookup = [sample / (loops * query_count) for sample in samples]
            median_value = statistics.median(per_lookup)
            evidence_rows.append({
                "size": size,
                "method": method,
                "median_seconds_per_lookup": median_value,
                "samples_seconds_per_lookup": per_lookup,
                "loops_per_repeat": loops,
                "queries_per_loop": query_count,
                "correctness_passed": True,
            })
            for repeat_number, elapsed in enumerate(samples, start=1):
                raw_rows.append({
                    "timestamp_utc": now,
                    "collection_size": size,
                    "method": method,
                    "repeat": repeat_number,
                    "loops_per_repeat": loops,
                    "queries_per_loop": query_count,
                    "elapsed_seconds": repr(elapsed),
                    "seconds_per_lookup": repr(elapsed / (loops * query_count)),
                    "correctness_passed": True,
                })
        print(f"n={size}: correctness check passed")

    with RAW_PATH.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(raw_rows[0]))
        writer.writeheader()
        writer.writerows(raw_rows)

    largest = [row for row in evidence_rows if row["size"] == sizes[-1]]
    list_median = next(row["median_seconds_per_lookup"] for row in largest if row["method"] == "list_membership")
    set_median = next(row["median_seconds_per_lookup"] for row in largest if row["method"] == "set_membership")
    if set_median < list_median:
        comparison = "Set membership was faster in the largest tested case on this run."
    elif set_median > list_median:
        comparison = "List membership was faster in the largest tested case on this run."
    else:
        comparison = "The measured medians were equal in the largest tested case on this run."

    record = {
        "id": RECORD_ID,
        "task": "interpret_evidence",
        "category": "performance_evidence",
        "instruction": (
            "Interpret the measured list-versus-set membership timings. State what the local "
            "measurements support, distinguish the synthetic workload from real application "
            "traffic, and explain the limits of the comparison."
        ),
        "input": {
            "code": None,
            "context": {
                "benchmark_name": "Python list membership versus set membership",
                "scenario_type": "controlled_benchmark",
                "workload_note": "The lookup values and queries are generated synthetic test inputs.",
                "measurement_note": "Timing samples were measured locally by this script; no timings are prefilled.",
                "timestamp_utc": now,
                "python_version": sys.version,
                "platform": platform.platform(),
                "processor": platform.processor(),
                "collection_sizes": sizes,
                "queries_per_loop": query_count,
                "query_mix": "50 present values and 50 absent values per loop",
                "repetitions": repetitions,
                "timing_method": "timeit.Timer.autorange followed by timeit.repeat",
                "scope_limit": "Set construction is outside the timed membership operation; results are not production workload measurements.",
            },
            "evidence": [
                {
                    "type": "runtime_timing",
                    "description": f"Measured {row['method']} at collection size {row['size']}; set construction excluded from lookup timing.",
                    "data": {
                        "collection_size": row["size"],
                        "method": row["method"],
                        "median_seconds_per_lookup": row["median_seconds_per_lookup"],
                        "samples_seconds_per_lookup": row["samples_seconds_per_lookup"],
                        "loops_per_repeat": row["loops_per_repeat"],
                        "queries_per_loop": row["queries_per_loop"],
                        "correctness_passed": row["correctness_passed"],
                    },
                    "measurement_status": "measured",
                    "artifact_ref": "data/benchmarks/PERF-0101_raw.csv",
                }
                for row in evidence_rows
            ],
        },
        "expected_output": {
            "summary": f"{comparison} Interpret all results as local microbenchmark evidence, not a universal performance guarantee.",
            "findings": [
                {"issue": "Lookup timings vary by collection type and tested size; use the recorded measurements rather than assuming a result.", "severity": "low"}
            ],
            "evidence": [
                {
                    "claim": f"Measured {row['method']} at collection size {row['size']}.",
                    "evidence_index": index,
                    "interpretation": (
                        f"Median {row['median_seconds_per_lookup']:.9g} seconds per lookup over "
                        f"{repetitions} repeated samples; correctness check passed."
                    ),
                }
                for index, row in enumerate(evidence_rows)
            ],
            "likely_causes": [
                {
                    "cause": "List membership checks elements sequentially, while set membership uses hashing on average.",
                    "confidence": "high",
                    "rationale": "This is the expected mechanism for the tested built-in types; observed timings remain specific to this environment and workload.",
                }
            ],
            "recommendations": [
                {
                    "action": "Consider a set for repeated membership checks when values are hashable and membership lookup is a measured bottleneck.",
                    "rationale": "Set membership is expected O(1) average-case, whereas list membership is O(n); confirm the real workload before changing application code.",
                    "assumptions": ["Membership semantics remain equivalent.", "Values are hashable.", "Set construction and memory costs are acceptable."],
                }
            ],
            "tradeoffs": [
                {
                    "recommendation": "Use a set for repeated membership lookups when justified by measurements.",
                    "tradeoff": "Building and storing the set costs time and memory; this benchmark excludes construction from the timed lookup operation.",
                }
            ],
            "validation_steps": [
                {"test": "Run correctness checks on representative application inputs.", "success_criterion": "List and set implementations return identical membership results for all tested inputs."},
                {"test": "Benchmark the actual application workload, including set construction when it occurs per request or operation.", "success_criterion": "The end-to-end timing and memory tradeoff supports the proposed change under comparable conditions."},
            ],
            "uncertainty": [
                "Synthetic queries do not represent production traffic.",
                "Results may vary with Python version, hardware, workload mix, and system load.",
                "Set construction time and memory use are not included in the membership timing.",
            ],
            "readiness": {
                "status": "conditional",
                "reasons": ["Benchmark record is locally measured and schema-validated, but requires human review before training use."],
            },
        },
    }

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(record), key=lambda error: list(map(str, error.absolute_path)))
    if errors:
        RAW_PATH.unlink(missing_ok=True)
        for error in errors:
            location = "/".join(map(str, error.absolute_path)) or "<root>"
            print(f"Schema error at {location}: {error.message}")
        raise SystemExit("Schema validation failed; record was not added.")

    # Write candidate record and manifest only after successful validation.
    with CANDIDATES_PATH.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    manifest_row = {
        "id": RECORD_ID,
        "source_type": "controlled_benchmark",
        "source_reference": "local_experiment",
        "license": "project_generated",
        "measurement_status": "measured",
        "environment_ref": "data/benchmarks/PERF-0101.json",
        "verification_status": "candidate",
        "reviewer": "",
        "review_notes": "Schema-valid local benchmark; correctness passed; human review pending.",
        "split": "unassigned",
    }
    with MANIFEST_PATH.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=manifest_columns)
        writer.writerow(manifest_row)
    with RECORD_PATH.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    print(f"\nSchema validation: PASS ({RECORD_ID})")
    print(f"Candidate appended: {CANDIDATES_PATH.relative_to(ROOT)}")
    print(f"Manifest updated:   {MANIFEST_PATH.relative_to(ROOT)}")
    print(f"Record copy:        {RECORD_PATH.relative_to(ROOT)}")
    print(f"Raw timings:        {RAW_PATH.relative_to(ROOT)}")
    print("\nMedian seconds per lookup:")
    for row in evidence_rows:
        print(f"  n={row['size']:>5} {row['method']:<16} {row['median_seconds_per_lookup']:.9g}")


if __name__ == "__main__":
    main()
