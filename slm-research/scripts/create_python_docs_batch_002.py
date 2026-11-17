import csv
import json
import re
from pathlib import Path
from jsonschema import Draft202012Validator

root = Path(".")
schema = json.loads(
    (root / "configs/dataset_schema.json").read_text(encoding="utf-8-sig")
)
validator = Draft202012Validator(schema)

source_dir = root / "data/source_docs/python314"
batch1 = root / "data/staging/python_docs_batch_001"
out_dir = root / "data/staging/python_docs_batch_002"

for name in ["timeit.html", "profile.html", "tracemalloc.html"]:
    if not (source_dir / name).exists():
        raise SystemExit(f"Missing source file: {source_dir / name}")

used = set()

for path in [
    root / "data/raw/performance_dataset_candidates.jsonl",
    batch1 / "candidates.jsonl",
]:
    if path.exists():
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    used.add(json.loads(line)["id"])

for path in [
    root / "data/raw/dataset_manifest.csv",
    batch1 / "manifest.csv",
]:
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("id"):
                    used.add(row["id"])

nums = [
    int(m.group(1)) for x in used
    if (m := re.fullmatch(r"PERF-(\d+)", x))
]
next_num = max(nums, default=0) + 1

specs = [
    {
        "title": "Benchmarking a small code change with timeit",
        "task": "validate_optimization",
        "category": "performance_evidence",
        "file": "timeit.html",
        "url": "https://docs.python.org/3.14/library/timeit.html",
        "section": "Python Interface; repeat; Notes",
        "fact": (
            "timeit provides repeated timing for small code snippets. "
            "Setup execution is excluded from the timed statement, and "
            "garbage collection is disabled by default during timing."
        ),
        "scenario": (
            "A developer wants to compare two small implementations but "
            "has not supplied actual timing results."
        ),
        "answer": (
            "Use timeit with equivalent inputs and repeated runs. Ensure "
            "setup costs are treated consistently and consider whether "
            "garbage collection is part of the workload. Documentation "
            "alone does not establish which implementation is faster."
        ),
        "action": (
            "Benchmark both implementations with the same representative "
            "inputs, repeat the measurements, and document the environment "
            "and garbage-collection settings."
        ),
        "uncertainty": [
            "No measured results were supplied.",
            "Machine load and benchmark design can affect timing.",
            "Excluding setup may be inappropriate if setup is part of real workload cost."
        ],
    },
    {
        "title": "Using cProfile to locate expensive functions",
        "task": "interpret_evidence",
        "category": "diagnostic_reasoning",
        "file": "profile.html",
        "url": "https://docs.python.org/3.14/library/profile.html",
        "section": "Introduction to the profilers; Stats Class; Limitations",
        "fact": (
            "cProfile provides deterministic profiling statistics, including "
            "call counts and timing information. Profilers introduce overhead "
            "and are intended for profiling rather than benchmarking."
        ),
        "scenario": (
            "An application is slow, but the developer has not supplied "
            "a profile report or timing measurements."
        ),
        "answer": (
            "Profile a representative execution with cProfile and inspect "
            "function call counts, internal time, and cumulative time. "
            "Treat the profile as diagnostic evidence, not as an unbiased "
            "benchmark of absolute execution time."
        ),
        "action": (
            "Collect and inspect a reproducible cProfile report, investigate "
            "the dominant relevant functions, then benchmark proposed changes "
            "separately."
        ),
        "uncertainty": [
            "No profile output or application code was supplied.",
            "Profiler overhead can affect observed execution.",
            "A hot function is not automatically the root cause of user-visible latency."
        ],
    },
    {
        "title": "Investigating memory growth with tracemalloc",
        "task": "diagnose",
        "category": "python_performance",
        "file": "tracemalloc.html",
        "url": "https://docs.python.org/3.14/library/tracemalloc.html",
        "section": "start; take_snapshot; Snapshot.compare_to",
        "fact": (
            "tracemalloc traces Python memory allocations and can compare "
            "snapshots. A snapshot excludes allocations made before tracing starts."
        ),
        "scenario": (
            "A Python process appears to consume more memory over time, "
            "but no snapshots or memory measurements have been provided."
        ),
        "answer": (
            "Start tracing early, capture snapshots at comparable workload "
            "points, and compare allocation statistics. Results describe "
            "traced Python allocations and do not by themselves prove a "
            "memory leak or account for all process memory."
        ),
        "action": (
            "Capture and compare snapshots around repeated representative "
            "workloads, inspect growing allocation sites, and corroborate "
            "the findings with appropriate process-memory measurements."
        ),
        "uncertainty": [
            "No snapshots or memory measurements were supplied.",
            "Allocations made before tracing starts are not included in snapshots.",
            "Traced Python allocations do not necessarily equal total process memory."
        ],
    },
]

records, manifest = [], []

for i, s in enumerate(specs):
    record_id = f"PERF-{next_num + i:04d}"
    if record_id in used:
        raise SystemExit(f"ID collision: {record_id}")

    evidence = {
        "type": "official_documentation",
        "description": f"Documented behavior; section: {s['section']}.",
        "data": {
            "source_url": s["url"],
            "source_title": s["file"],
            "documentation_version": "Python 3.14",
            "section": s["section"],
            "documented_claim": s["fact"],
            "actual_measurements_supplied": False,
        },
        "measurement_status": "documented",
        "artifact_ref": str(source_dir / s["file"]).replace("\\", "/"),
    }

    record = {
        "id": record_id,
        "task": s["task"],
        "category": s["category"],
        "instruction": (
            "Analyze the scenario using the supplied documentation. "
            "Separate documented facts from hypotheses, state uncertainty, "
            "and recommend validation without inventing measurements."
        ),
        "input": {
            "code": None,
            "context": {
                "title": s["title"],
                "scenario": s["scenario"],
                "source_reference": s["url"],
                "source_type": "official_documentation",
                "source_section": s["section"],
                "scenario_type": "constructed_diagnostic_example",
                "measurement_note": "No application-specific measurements supplied.",
                "review_status": "pending_review",
            },
            "evidence": [evidence],
        },
        "expected_output": {
            "summary": s["answer"],
            "findings": [{"issue": s["title"], "severity": "medium"}],
            "evidence": [{
                "claim": s["fact"],
                "evidence_index": 0,
                "interpretation": (
                    "The source documents the tool's behavior; it does not "
                    "supply measurements for the scenario."
                ),
            }],
            "likely_causes": [{
                "cause": s["answer"],
                "confidence": "medium",
                "rationale": (
                    "This is a documentation-based interpretation; "
                    "application-specific conclusions require evidence."
                ),
            }],
            "recommendations": [{
                "action": s["action"],
                "rationale": "Collect reproducible evidence before drawing conclusions.",
                "assumptions": [
                    "The test workload represents the behavior being investigated.",
                    "Correctness and operational requirements remain satisfied.",
                ],
            }],
            "tradeoffs": [{
                "recommendation": s["action"],
                "tradeoff": (
                    "Instrumentation, measurement overhead, workload choice, "
                    "and environment may affect results."
                ),
            }],
            "validation_steps": [
                {
                    "test": "Run the recommended measurement on a representative workload.",
                    "success_criterion": "The resulting evidence is reproducible and documented.",
                },
                {
                    "test": "Check functional behavior before and after any optimization.",
                    "success_criterion": "The implementation preserves the required behavior.",
                },
            ],
            "uncertainty": s["uncertainty"],
            "readiness": {
                "status": "conditional",
                "reasons": [
                    "Technical review remains pending.",
                    "Verify applicable source license and attribution requirements.",
                    "Schema validity does not establish training suitability.",
                ],
            },
        },
    }

    errors = list(validator.iter_errors(record))
    if errors:
        for err in errors:
            print(record_id, list(err.path), err.message)
        raise SystemExit("Schema validation failed; no batch files written.")

    records.append(record)
    manifest.append({
        "id": record_id,
        "source_type": "official_documentation",
        "source_reference": s["url"] + "#" + s["section"].replace(" ", "-"),
        "license": "verify applicable PSF documentation license and attribution terms",
        "measurement_status": "documented",
        "environment_ref": "",
        "verification_status": "pending_review",
        "reviewer": "",
        "review_notes": "Documentation-derived candidate; no measured result claimed.",
        "split": "unassigned",
    })

out_dir.mkdir(parents=True, exist_ok=True)
with (out_dir / "candidates.jsonl").open("w", encoding="utf-8", newline="\n") as f:
    for record in records:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

with (out_dir / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "id", "source_type", "source_reference", "license",
        "measurement_status", "environment_ref", "verification_status",
        "reviewer", "review_notes", "split"
    ])
    writer.writeheader()
    writer.writerows(manifest)

report = [
    "Batch 002 validation report",
    f"Records written: {len(records)}",
    "Schema validation: PASS",
    "Main dataset modified: NO",
    "Main manifest modified: NO",
    "Training split assigned: NO",
    "Technical and license review: PENDING",
]
(out_dir / "validation_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
print("\n".join(report))
print("Output:", out_dir.resolve())
print("IDs:", ", ".join(r["id"] for r in records))
