"""Run a local repeated-computation versus caching benchmark.

Run from the repository root:
    python scripts/benchmark_caching.py

Uses the existing dataset schema and does not overwrite existing records.
"""
from __future__ import annotations

import csv
import json
import platform
import statistics
import sys
import timeit
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
CANDIDATES_PATH = ROOT / "data" / "raw" / "performance_dataset_candidates.jsonl"
MANIFEST_PATH = ROOT / "data" / "raw" / "dataset_manifest.csv"
OUTPUT_DIR = ROOT / "data" / "benchmarks"
RECORD_ID = "PERF-0102"
RECORD_PATH = OUTPUT_DIR / f"{RECORD_ID}.json"
RAW_PATH = OUTPUT_DIR / f"{RECORD_ID}_raw.csv"


def fib_uncached(n: int) -> int:
    """Deliberately repetitive recursive computation for a controlled demo."""
    if n < 2:
        return n
    return fib_uncached(n - 1) + fib_uncached(n - 2)


@lru_cache(maxsize=None)
def fib_cached(n: int) -> int:
    """Same result, memoizing previously computed inputs."""
    if n < 2:
        return n
    return fib_cached(n - 1) + fib_cached(n - 2)


def main() -> None:
    for path in (SCHEMA_PATH, CANDIDATES_PATH, MANIFEST_PATH):
        if not path.exists():
            raise SystemExit(f"Required project file not found: {path}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if RECORD_PATH.exists() or RAW_PATH.exists():
        raise SystemExit(f"Output already exists: {RECORD_PATH} or {RAW_PATH}")

    candidates = [
        json.loads(line)
        for line in CANDIDATES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if any(row.get("id") == RECORD_ID for row in candidates):
        raise SystemExit(f"{RECORD_ID} already exists in candidate dataset")

    with MANIFEST_PATH.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        manifest_columns = reader.fieldnames
        manifest_rows = list(reader)
    if not manifest_columns:
        raise SystemExit("Dataset manifest has no header")
    if any(row.get("id") == RECORD_ID for row in manifest_rows):
        raise SystemExit(f"{RECORD_ID} already exists in manifest")

    sizes = [20, 25, 28]
    repetitions = 5
    now = datetime.now(timezone.utc).isoformat()
    evidence_rows: list[dict] = []
    raw_rows: list[dict] = []

    for n in sizes:
        expected = fib_uncached(n)
        fib_cached.cache_clear()
        actual_cached = fib_cached(n)
        if expected != actual_cached:
            raise RuntimeError(f"Correctness check failed for n={n}")

        # Measure uncached calls separately from warmed cache-hit calls.
        for method, statement, setup in (
            (
                "uncached_recomputation",
                "fib_uncached(n)",
                {"fib_uncached": fib_uncached, "n": n},
            ),
            (
                "cached_repeated_call",
                "fib_cached(n)",
                {"fib_cached": fib_cached, "n": n},
            ),
        ):
            if method == "cached_repeated_call":
                fib_cached.cache_clear()
                fib_cached(n)  # Warm cache before timing repeated cache hits.

            timer = timeit.Timer(statement, globals=setup)
            loops, _ = timer.autorange()
            samples = timer.repeat(repeat=repetitions, number=loops)
            per_call = [sample / loops for sample in samples]
            evidence_rows.append({
                "n": n,
                "method": method,
                "median_seconds_per_call": statistics.median(per_call),
                "samples_seconds_per_call": per_call,
                "loops_per_repeat": loops,
                "correctness_passed": True,
            })
            for repeat_number, elapsed in enumerate(samples, start=1):
                raw_rows.append({
                    "timestamp_utc": now,
                    "input_n": n,
                    "method": method,
                    "repeat": repeat_number,
                    "loops_per_repeat": loops,
                    "elapsed_seconds": repr(elapsed),
                    "seconds_per_call": repr(elapsed / loops),
                    "correctness_passed": True,
                })
        print(f"n={n}: correctness check passed")

    # Summarize only the largest tested input; include all measured rows as evidence.
    largest = [r for r in evidence_rows if r["n"] == sizes[-1]]
    uncached_median = next(
        r["median_seconds_per_call"] for r in largest
        if r["method"] == "uncached_recomputation"
    )
    cached_median = next(
        r["median_seconds_per_call"] for r in largest
        if r["method"] == "cached_repeated_call"
    )
    if cached_median < uncached_median:
        comparison = "The warmed cached call was faster in the largest tested case on this run."
    elif cached_median > uncached_median:
        comparison = "The uncached call was faster in the largest tested case on this run."
    else:
        comparison = "The measured medians were equal in the largest tested case on this run."

    record = {
        "id": RECORD_ID,
        "task": "interpret_evidence",
        "category": "performance_evidence",
        "instruction": (
            "Interpret the measured repeated-computation versus caching timings. "
            "Distinguish cold computation from warmed cache-hit timing, state the "
            "limits of this synthetic recursive workload, and do not claim that "
            "caching is always beneficial."
        ),
        "input": {
            "code": None,
            "context": {
                "benchmark_name": "Repeated Fibonacci computation versus memoization",
                "scenario_type": "controlled_benchmark",
                "workload_note": (
                    "Synthetic recursive Fibonacci workload; the same input is called "
                    "repeatedly. This intentionally illustrates a cache-friendly pure function."
                ),
                "measurement_note": (
                    "Timings are measured locally by timeit. Cached calls are warmed "
                    "before timing; uncached calls recompute recursively."
                ),
                "timestamp_utc": now,
                "python_version": sys.version,
                "platform": platform.platform(),
                "processor": platform.processor(),
                "input_sizes": sizes,
                "repetitions": repetitions,
                "timing_method": "timeit.Timer.autorange followed by timeit.repeat",
                "scope_limit": (
                    "This is a synthetic microbenchmark, not production traffic. "
                    "It does not measure cache memory use or cold-cache latency as a separate result."
                ),
            },
            "evidence": [
                {
                    "type": "runtime_timing",
                    "description": (
                        f"Measured {row['method']} for Fibonacci input n={row['n']}."
                    ),
                    "data": {
                        "input_n": row["n"],
                        "method": row["method"],
                        "median_seconds_per_call": row["median_seconds_per_call"],
                        "samples_seconds_per_call": row["samples_seconds_per_call"],
                        "loops_per_repeat": row["loops_per_repeat"],
                        "correctness_passed": row["correctness_passed"],
                    },
                    "measurement_status": "measured",
                    "artifact_ref": "data/benchmarks/PERF-0102_raw.csv",
                }
                for row in evidence_rows
            ],
        },
        "expected_output": {
            "summary": (
                f"{comparison} Treat the result as local microbenchmark evidence, "
                "not a universal guarantee."
            ),
            "findings": [
                {
                    "issue": "Repeated deterministic computation may be avoidable when results can be safely reused.",
                    "severity": "low",
                }
            ],
            "evidence": [
                {
                    "claim": f"Measured {row['method']} for n={row['n']}.",
                    "evidence_index": index,
                    "interpretation": (
                        f"Median {row['median_seconds_per_call']:.9g} seconds per call "
                        f"over {repetitions} repeated samples; correctness passed."
                    ),
                }
                for index, row in enumerate(evidence_rows)
            ],
            "likely_causes": [
                {
                    "cause": "Memoization can avoid repeating a deterministic function's computation for an input already in the cache.",
                    "confidence": "high",
                    "rationale": (
                        "This mechanism applies to the pure recursive function used here; "
                        "benefit depends on repeated inputs, cache behavior, and workload."
                    ),
                }
            ],
            "recommendations": [
                {
                    "action": "Consider caching only when repeated calls and profiling show recomputation is a meaningful bottleneck.",
                    "rationale": "Validate the real workload and cache hit rate before adopting caching.",
                    "assumptions": [
                        "The function is deterministic for the cache key.",
                        "Reusing a prior result is semantically safe.",
                        "Cache memory and invalidation behavior are acceptable.",
                    ],
                }
            ],
            "tradeoffs": [
                {
                    "recommendation": "Use memoization for suitable repeated computations when evidence supports it.",
                    "tradeoff": "Caching consumes memory and may return stale or incorrect results if dependencies are omitted from the cache key or values change.",
                }
            ],
            "validation_steps": [
                {
                    "test": "Compare cached and uncached results across representative inputs.",
                    "success_criterion": "Results match for every tested input.",
                },
                {
                    "test": "Profile the actual application workload and account for cache misses, memory, and invalidation.",
                    "success_criterion": "End-to-end measurements justify the caching tradeoff.",
                },
            ],
            "uncertainty": [
                "The recursive Fibonacci example is deliberately cache-friendly and not representative of every function.",
                "Warm-cache timings exclude initial cache population.",
                "Results vary by runtime, hardware, and workload.",
            ],
            "readiness": {
                "status": "conditional",
                "reasons": [
                    "Locally measured candidate; correctness passed, but human review is required before training use."
                ],
            },
        },
    }

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(record),
        key=lambda error: list(map(str, error.absolute_path)),
    )
    if errors:
        for error in errors:
            location = "/".join(map(str, error.absolute_path)) or "<root>"
            print(f"Schema error at {location}: {error.message}")
        raise SystemExit("Schema validation failed; dataset and manifest were not modified.")

    # Validate first; create artifacts with exclusive mode to avoid overwriting.
    with RAW_PATH.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(raw_rows[0]))
        writer.writeheader()
        writer.writerows(raw_rows)
    try:
        with RECORD_PATH.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with CANDIDATES_PATH.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        manifest_row = {
            "id": RECORD_ID,
            "source_type": "controlled_benchmark",
            "source_reference": "local_experiment",
            "license": "project_generated",
            "measurement_status": "measured",
            "environment_ref": "data/benchmarks/PERF-0102.json",
            "verification_status": "candidate",
            "reviewer": "",
            "review_notes": "Schema-valid local caching benchmark; correctness passed; human review pending.",
            "split": "unassigned",
        }
        with MANIFEST_PATH.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=manifest_columns)
            writer.writerow(manifest_row)
    except Exception:
        # Do not attempt to silently rewrite the dataset if a later filesystem step fails.
        print("A write step failed. Check the files listed below before rerunning:")
        print(RECORD_PATH)
        print(RAW_PATH)
        raise

    print(f"\nSchema validation: PASS ({RECORD_ID})")
    print(f"Candidate appended: {CANDIDATES_PATH.relative_to(ROOT)}")
    print(f"Manifest updated:   {MANIFEST_PATH.relative_to(ROOT)}")
    print(f"Record copy:        {RECORD_PATH.relative_to(ROOT)}")
    print(f"Raw timings:        {RAW_PATH.relative_to(ROOT)}")
    print("\nMedian seconds per call:")
    for row in evidence_rows:
        print(
            f"  n={row['n']:>2} {row['method']:<24} "
            f"{row['median_seconds_per_call']:.9g}"
        )


if __name__ == "__main__":
    main()
