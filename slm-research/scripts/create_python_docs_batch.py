import csv
import json
import re
from pathlib import Path
from datetime import date
from jsonschema import Draft202012Validator

root = Path(".")
schema_path = root / "configs/dataset_schema.json"
source_path = root / "data/source_docs/python314/time-complexity.html"
out_dir = root / "data/staging/python_docs_batch_001"
out_jsonl = out_dir / "candidates.jsonl"
out_manifest = out_dir / "manifest.csv"
report_path = out_dir / "validation_report.txt"

if not schema_path.exists():
    raise SystemExit(f"Missing schema: {schema_path}")
if not source_path.exists():
    raise SystemExit(f"Missing source HTML: {source_path}")

schema = json.loads(schema_path.read_text(encoding="utf-8-sig"))
validator = Draft202012Validator(schema)

# Check IDs across the current dataset and manifest before creating records.
used_ids = set()
for path in [
    root / "data/raw/performance_dataset_candidates.jsonl",
    root / "data/raw/dataset_manifest.csv",
]:
    if not path.exists():
        continue
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    used_ids.add(json.loads(line)["id"])
    else:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("id"):
                    used_ids.add(row["id"])

numbers = [
    int(m.group(1)) for value in used_ids
    if (m := re.fullmatch(r"PERF-(\d+)", value))
]
next_id = max(numbers, default=0) + 1

source_url = "https://docs.python.org/3.14/library/time-complexity.html"
source_hash_note = (
    "Local HTML snapshot downloaded 2026-10-20; "
    "verify exact page version and applicable license before redistribution."
)

specs = [
    {
        "task": "diagnose",
        "category": "python_performance",
        "title": "Repeated list membership checks",
        "scenario": (
            "A Python program repeatedly checks whether requested IDs "
            "are present in a list of registered IDs. No runtime measurements "
            "or production incident details are provided."
        ),
        "claim": (
            "The Python documentation lists list membership as O(n) "
            "in the size of the list."
        ),
        "answer": (
            "List membership may scan elements until a match is found or "
            "the list is exhausted, so its documented time complexity is "
            "O(n). This establishes an algorithmic cost, not a measured "
            "bottleneck in the described program."
        ),
        "recommendation": (
            "If membership checks dominate the workload, evaluate a set "
            "for repeated lookups, after checking ordering, duplicates, "
            "hashability, construction cost, and memory requirements."
        ),
        "uncertainty": [
            "No code profile or runtime measurements were supplied.",
            "The documentation describes CPython; other implementations may differ.",
            "The scenario is a constructed diagnostic example, not a real incident."
        ],
        "section": "list",
    },
    {
        "task": "recommend_optimization",
        "category": "python_performance",
        "title": "Choosing a set for repeated membership checks",
        "scenario": (
            "A developer is considering replacing repeated membership "
            "checks against a list with checks against a set. No benchmark "
            "results are provided."
        ),
        "claim": (
            "The Python documentation describes set membership as O(1) "
            "average-case and O(n) worst-case."
        ),
        "answer": (
            "A set can be a good candidate for repeated membership checks "
            "because average-case lookup is O(1), while worst-case lookup "
            "can be O(n). This complexity comparison alone does not prove "
            "that the change improves the application's end-to-end runtime."
        ),
        "recommendation": (
            "Preserve the original implementation as a baseline, verify "
            "semantic equivalence, and benchmark both versions on the "
            "representative workload and environment."
        ),
        "uncertainty": [
            "No measured speedup is established by the documentation.",
            "Set construction, memory use, input hashability, and workload affect the decision.",
            "Worst-case behavior differs from average-case behavior."
        ],
        "section": "set, frozenset",
    },
    {
        "task": "interpret_evidence",
        "category": "performance_evidence",
        "title": "Interpreting dictionary lookup complexity",
        "scenario": (
            "A developer cites Python's documented dictionary lookup "
            "complexity to explain a suspected application performance issue. "
            "No profiler output or runtime measurements are supplied."
        ),
        "claim": (
            "The Python documentation describes dictionary operations "
            "using average-case and worst-case complexity, with lookup "
            "typically O(1) on average and O(n) in the worst case."
        ),
        "answer": (
            "The documented complexity is useful background but does not "
            "show that dictionary lookup is the application's bottleneck. "
            "Inspect the actual code and profile a representative workload "
            "before attributing observed latency to dictionary operations."
        ),
        "recommendation": (
            "Collect profiling evidence and repeatable measurements; "
            "report only conclusions supported by those results."
        ),
        "uncertainty": [
            "No profiling trace, workload description, or timing data was supplied.",
            "The documented complexity is not an application-specific measurement."
        ],
        "section": "dict",
    },
]

records = []
manifest = []

for offset, spec in enumerate(specs):
    record_id = f"PERF-{next_id + offset:04d}"
    if record_id in used_ids:
        raise SystemExit(f"ID collision: {record_id}")

    evidence = {
        "type": "official_documentation",
        "description": (
            f"Documented complexity claim from Python 3.14 documentation, "
            f"section '{spec['section']}'. Not a measured benchmark."
        ),
        "data": {
            "source_url": source_url,
            "source_title": "Time complexity of operations on built-in types",
            "documentation_version": "Python 3.14 documentation",
            "section": spec["section"],
            "claim_summary": spec["claim"],
            "scenario_is_constructed": True,
            "actual_measurements_supplied": False,
            "source_snapshot_note": source_hash_note,
        },
        "measurement_status": "documented",
        "artifact_ref": "data/source_docs/python314/time-complexity.html",
    }

    record = {
        "id": record_id,
        "task": spec["task"],
        "category": spec["category"],
        "instruction": (
            "Analyze the scenario using the supplied evidence. "
            "Separate documented facts from hypotheses, state uncertainty, "
            "and recommend validation without inventing measurements."
        ),
        "input": {
            "code": None,
            "context": {
                "title": spec["title"],
                "scenario": spec["scenario"],
                "source_reference": source_url,
                "source_type": "official_documentation",
                "source_section": spec["section"],
                "scenario_type": "constructed_from_documented_principle",
                "measurement_note": (
                    "No real runtime measurements or production incident are claimed."
                ),
                "review_status": "pending_mentor_and_technical_review",
            },
            "evidence": [evidence],
        },
        "expected_output": {
            "summary": spec["answer"],
            "findings": [{
                "issue": spec["title"],
                "severity": "medium",
            }],
            "evidence": [{
                "claim": spec["claim"],
                "evidence_index": 0,
                "interpretation": (
                    "The cited documentation supports the stated complexity "
                    "principle, not an application-specific measured result."
                ),
            }],
            "likely_causes": [{
                "cause": spec["answer"],
                "confidence": "medium",
                "rationale": (
                    "This is a documented general principle. Whether it "
                    "explains a real performance problem requires application evidence."
                ),
            }],
            "recommendations": [{
                "action": spec["recommendation"],
                "rationale": (
                    "Use documented complexity to guide investigation, "
                    "then validate against the actual workload."
                ),
                "assumptions": [
                    "The scenario accurately represents the behavior being investigated.",
                    "Functional behavior must remain correct after any change.",
                ],
            }],
            "tradeoffs": [{
                "recommendation": spec["recommendation"],
                "tradeoff": (
                    "Potential memory, construction, maintainability, and "
                    "worst-case behavior costs must be considered."
                ),
            }],
            "validation_steps": [
                {
                    "test": "Inspect the actual code and profile a representative workload.",
                    "success_criterion": (
                        "The suspected operation and its contribution to runtime "
                        "are supported by profiling evidence."
                    ),
                },
                {
                    "test": "Compare baseline and candidate implementations with repeated measurements.",
                    "success_criterion": (
                        "Report reproducible results and the test environment; "
                        "do not infer a speedup from Big-O notation alone."
                    ),
                },
            ],
            "uncertainty": spec["uncertainty"],
            "readiness": {
                "status": "conditional",
                "reasons": [
                    "Candidate batch awaits mentor and technical review.",
                    "Verify source license and attribution requirements before redistribution.",
                    "Schema validity alone does not establish technical correctness.",
                ],
            },
        },
    }

    errors = sorted(validator.iter_errors(record), key=lambda e: list(e.path))
    if errors:
        print(f"\nINVALID RECORD: {record_id}")
        for error in errors:
            print("Path:", "/".join(map(str, error.path)), "-", error.message)
        raise SystemExit("Validation failed; no batch files written.")

    records.append(record)
    manifest.append({
        "id": record_id,
        "source_type": "official_documentation",
        "source_reference": f"{source_url}#{spec['section'].replace(' ', '-')}",
        "license": "verify applicable PSF documentation license and attribution terms",
        "measurement_status": "documented",
        "environment_ref": "",
        "verification_status": "pending_review",
        "reviewer": "",
        "review_notes": (
            "Constructed diagnostic candidate; no runtime measurement claimed. "
            "Technical, source-term, attribution and mentor review pending."
        ),
        "split": "unassigned",
    })

out_dir.mkdir(parents=True, exist_ok=True)

with out_jsonl.open("w", encoding="utf-8", newline="\n") as f:
    for record in records:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

with out_manifest.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "id", "source_type", "source_reference", "license",
        "measurement_status", "environment_ref", "verification_status",
        "reviewer", "review_notes", "split"
    ])
    writer.writeheader()
    writer.writerows(manifest)

report = [
    "Batch 001 validation report",
    f"Date: {date.today().isoformat()}",
    f"Records written: {len(records)}",
    "Schema validation: PASS",
    "Main candidate dataset modified: NO",
    "Main manifest modified: NO",
    "Training split assigned: NO",
    "Mentor/source/license review: PENDING",
]
report_path.write_text("\n".join(report) + "\n", encoding="utf-8")

print("\n".join(report))
print("Staging JSONL:", out_jsonl.resolve())
print("Staging manifest:", out_manifest.resolve())
print("Report:", report_path.resolve())
