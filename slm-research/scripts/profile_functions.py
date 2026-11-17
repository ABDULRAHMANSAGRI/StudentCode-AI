
from __future__ import annotations

import csv
import json
import platform
import pstats
import statistics
import sys
import time
import cProfile

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]

SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
CANDIDATES_PATH = ROOT / "data" / "raw" / "performance_dataset_candidates.jsonl"
MANIFEST_PATH = ROOT / "data" / "raw" / "dataset_manifest.csv"

OUTPUT_DIR = ROOT / "data" / "benchmarks"
RECORD_ID = "PERF-0104"

RECORD_PATH = OUTPUT_DIR / f"{RECORD_ID}.json"
RAW_PATH = OUTPUT_DIR / f"{RECORD_ID}_raw.csv"
PROFILE_PATH = OUTPUT_DIR / f"{RECORD_ID}.prof"
REPORT_PATH = OUTPUT_DIR / f"{RECORD_ID}_report.txt"


def normalize_text(text: str) -> str:
    return " ".join(text.lower().split())


def tokenize(text: str) -> list[str]:
    return normalize_text(text).split()


def count_words(text: str) -> Counter:
    return Counter(tokenize(text))


def analyze_documents(documents: list[str]) -> dict:
    total_words = 0
    global_counts = Counter()

    for document in documents:
        counts = count_words(document)
        total_words += sum(counts.values())
        global_counts.update(counts)

    return {
        "documents": len(documents),
        "total_words": total_words,
        "unique_words": len(global_counts),
        "most_common": global_counts.most_common(10),
    }


def build_workload() -> list[str]:
    base = (
        "Python performance profiling helps developers identify "
        "slow functions and optimize application execution. "
        "Profiling measures function calls and execution time. "
    )

    return [
        f"{base}document number {i} contains repeated words "
        f"for performance analysis and testing."
        for i in range(2500)
    ]


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    required = [SCHEMA_PATH, CANDIDATES_PATH, MANIFEST_PATH]
    for path in required:
        if not path.exists():
            raise SystemExit(f"Required file missing: {path}")

    output_files = [RECORD_PATH, RAW_PATH, PROFILE_PATH, REPORT_PATH]
    if any(path.exists() for path in output_files):
        raise SystemExit("One or more PERF-0104 output files already exist.")

    candidates = [
        json.loads(line)
        for line in CANDIDATES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    if any(row.get("id") == RECORD_ID for row in candidates):
        raise SystemExit(f"{RECORD_ID} already exists in candidates.")

    with MANIFEST_PATH.open(
        newline="", encoding="utf-8-sig"
    ) as handle:
        reader = csv.DictReader(handle)
        manifest_columns = reader.fieldnames
        manifest_rows = list(reader)

    if not manifest_columns:
        raise SystemExit("Manifest has no header.")

    if any(row.get("id") == RECORD_ID for row in manifest_rows):
        raise SystemExit(f"{RECORD_ID} already exists in manifest.")

    documents = build_workload()
    repetitions = 5
    raw_rows = []
    profiles = []
    start_timestamp = datetime.now(timezone.utc).isoformat()

    expected = analyze_documents(documents)

    for repeat_number in range(1, repetitions + 1):
        profiler = cProfile.Profile()

        wall_start = time.perf_counter()
        profiler.enable()
        result = analyze_documents(documents)
        profiler.disable()
        wall_seconds = time.perf_counter() - wall_start

        if result != expected:
            raise RuntimeError("Workload correctness check failed.")

        stats = pstats.Stats(profiler)
        profiles.append(stats)

        for (filename, line, function), values in stats.stats.items():
            primitive_calls, total_calls, total_time, cumulative_time, _ = values

            raw_rows.append({
                "timestamp_utc": start_timestamp,
                "repeat": repeat_number,
                "filename": filename,
                "line": line,
                "function": function,
                "primitive_calls": primitive_calls,
                "total_calls": total_calls,
                "total_time_seconds": repr(total_time),
                "cumulative_time_seconds": repr(cumulative_time),
                "wall_time_seconds": repr(wall_seconds),
            })

        print(
            f"Repeat {repeat_number}/{repetitions}: "
            f"correctness passed; wall time={wall_seconds:.6f}s"
        )

    # Save the final run's binary profiler data.
    profiles[-1].dump_stats(str(PROFILE_PATH))

    # Build an aggregate function summary across all repetitions.
    aggregate = {}

    for stats in profiles:
        for (filename, line, function), values in stats.stats.items():
            key = (filename, line, function)

            if key not in aggregate:
                aggregate[key] = {
                    "primitive_calls": 0,
                    "total_calls": 0,
                    "total_time": 0.0,
                    "cumulative_time": 0.0,
                }

            aggregate[key]["primitive_calls"] += values[0]
            aggregate[key]["total_calls"] += values[1]
            aggregate[key]["total_time"] += values[2]
            aggregate[key]["cumulative_time"] += values[3]

    ranked = sorted(
        aggregate.items(),
        key=lambda item: item[1]["cumulative_time"],
        reverse=True,
    )

    with REPORT_PATH.open("w", encoding="utf-8") as handle:
        handle.write("FUNCTION PROFILING REPORT\n")
        handle.write(f"Record: {RECORD_ID}\n")
        handle.write(f"Python: {sys.version}\n")
        handle.write(f"Platform: {platform.platform()}\n")
        handle.write(f"Repetitions: {repetitions}\n\n")
        handle.write("Top functions by cumulative time:\n\n")

        for (filename, line, function), values in ranked[:20]:
            handle.write(
                f"{function} | {filename}:{line} | "
                f"calls={values['total_calls']} | "
                f"total={values['total_time']:.9f}s | "
                f"cumulative={values['cumulative_time']:.9f}s\n"
            )

    with RAW_PATH.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(raw_rows[0]))
        writer.writeheader()
        writer.writerows(raw_rows)

    top_functions = [
        {
            "function": function,
            "filename": filename,
            "line": line,
            "total_calls": values["total_calls"],
            "primitive_calls": values["primitive_calls"],
            "total_time_seconds": values["total_time"],
            "cumulative_time_seconds": values["cumulative_time"],
        }
        for (filename, line, function), values in ranked[:10]
    ]

    wall_times = [
        float(row["wall_time_seconds"])
        for row in raw_rows
        if row["function"] == "analyze_documents"
    ]

    # One wall-time measurement per repetition.
    wall_times = wall_times[:repetitions]

    record = {
        "id": RECORD_ID,
        "task": "interpret_evidence",
        "category": "python_performance",
        "instruction": (
            "Interpret the cProfile function-level profiling evidence. "
            "Identify functions with high cumulative time and call counts. "
            "Distinguish total time from cumulative time and explain the "
            "limitations of this controlled synthetic workload."
        ),
        "input": {
            "code": (
                "def analyze_documents(documents):\n"
                "    total_words = 0\n"
                "    global_counts = Counter()\n"
                "    for document in documents:\n"
                "        counts = count_words(document)\n"
                "        total_words += sum(counts.values())\n"
                "        global_counts.update(counts)\n"
                "    return total_words, global_counts\n"
            ),
            "context": {
                "benchmark_name": "Python function-level profiling",
                "scenario_type": "controlled_synthetic_workload",
                "python_version": sys.version,
                "platform": platform.platform(),
                "processor": platform.processor(),
                "document_count": len(documents),
                "repetitions": repetitions,
                "profiler": "cProfile",
                "analysis_tool": "pstats",
                "timing_method": "time.perf_counter for wall time; cProfile for function statistics",
                "timestamp_utc": start_timestamp,
                "correctness_passed": True,
                "top_functions_by_cumulative_time": top_functions,
                "scope_limit": (
                    "Synthetic text-processing workload, not a production "
                    "application. Profiling overhead affects timings. "
                    "Cumulative time includes subcalls and must not be "
                    "summed across functions."
                ),
            },
            "evidence": [
                {
                    "type": "function_profile",
                    "description": "Function call counts and execution-time statistics collected using cProfile.",
                    "data": {
                        "top_functions": top_functions,
                        "repetitions": repetitions,
                        "correctness_passed": True,
                    },
                    "measurement_status": "measured",
                    "artifact_ref": f"data/benchmarks/{RECORD_ID}_raw.csv",
                },
                {
                    "type": "wall_time",
                    "description": "Wall-clock duration of the profiled workload.",
                    "data": {
                        "samples_seconds": wall_times,
                        "median_seconds": statistics.median(wall_times),
                    },
                    "measurement_status": "measured",
                    "artifact_ref": f"data/benchmarks/{RECORD_ID}_raw.csv",
                },
            ],
        },
        "expected_output": {
            "summary": (
                "The profile identifies where execution time accumulates "
                "within this synthetic document-processing workload. "
                "Interpret function timings in the context of their callers."
            ),
            "findings": [
                {
                    "issue": "Function-level execution costs differ; cumulative time includes time spent in subcalls.",
                    "severity": "low",
                }
            ],
            "evidence": [
                {
                    "claim": "cProfile collected function call and timing statistics.",
                    "evidence_index": 0,
                    "interpretation": (
                        "Use the recorded call counts, total time and "
                        "cumulative time to identify expensive functions."
                    ),
                },
                {
                    "claim": "The workload was measured repeatedly.",
                    "evidence_index": 1,
                    "interpretation": (
                        "The recorded wall-time samples describe this "
                        "local synthetic workload only."
                    ),
                },
            ],
            "likely_causes": [
                {
                    "cause": "Repeated tokenization and counting contribute to the workload's execution cost.",
                    "confidence": "medium",
                    "rationale": (
                        "The workload calls these functions for every "
                        "document; actual ranking must come from the profile."
                    ),
                }
            ],
            "recommendations": [
                {
                    "action": "Inspect the highest cumulative-time functions and validate any proposed optimization against the same workload.",
                    "rationale": "Profiling identifies candidates for investigation but does not itself prove an optimization is beneficial.",
                    "assumptions": [
                        "The workload is representative of the behavior being investigated.",
                        "Correctness must be preserved.",
                    ],
                }
            ],
            "tradeoffs": [
                {
                    "recommendation": "Optimize only functions supported by profiling evidence.",
                    "tradeoff": "Profiling adds overhead, and synthetic workload improvements may not transfer to real applications.",
                }
            ],
            "validation_steps": [
                {
                    "test": "Run the same workload before and after a proposed optimization.",
                    "success_criterion": "Correctness remains unchanged and repeated measurements demonstrate a reproducible improvement.",
                }
            ],
            "uncertainty": [
                "The workload is synthetic.",
                "cProfile adds measurement overhead.",
                "Cumulative times include subcalls.",
                "The results depend on this Python runtime and hardware.",
            ],
            "readiness": {
                "status": "conditional",
                "reasons": [
                    "Locally measured profiling candidate; human review is required before training use."
                ],
            },
        },
    }

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema).iter_errors(record))

    if errors:
        for error in errors:
            print("Schema error:", error.message)
        raise SystemExit("Schema validation failed.")

    # Save the structured record.
    with RECORD_PATH.open("x", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    # Append candidate and manifest entries only after validation.
    with CANDIDATES_PATH.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    manifest_row = {
        "id": RECORD_ID,
        "source_type": "controlled_benchmark",
        "source_reference": "local_cprofile_experiment",
        "license": "project_generated",
        "measurement_status": "measured",
        "environment_ref": f"data/benchmarks/{RECORD_ID}.json",
        "verification_status": "candidate",
        "reviewer": "",
        "review_notes": "cProfile candidate; correctness passed; human review pending.",
        "split": "unassigned",
    }

    with MANIFEST_PATH.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=manifest_columns)
        writer.writerow(manifest_row)

    print(f"\nSchema validation: PASS ({RECORD_ID})")
    print(f"Record: {RECORD_PATH.relative_to(ROOT)}")
    print(f"Raw CSV: {RAW_PATH.relative_to(ROOT)}")
    print(f"Binary profile: {PROFILE_PATH.relative_to(ROOT)}")
    print(f"Report: {REPORT_PATH.relative_to(ROOT)}")
    print("\nTop functions by cumulative time:")

    for (filename, line, function), values in ranked[:10]:
        print(
            f"{function:<24} calls={values['total_calls']:<8} "
            f"cumulative={values['cumulative_time']:.6f}s"
        )


if __name__ == "__main__":
    main()
