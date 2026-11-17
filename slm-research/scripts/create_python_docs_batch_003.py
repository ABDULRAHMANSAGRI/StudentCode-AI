
import csv
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
OUT_DIR = ROOT / "data" / "staging" / "python_docs_batch_003"

SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
validator = Draft202012Validator(SCHEMA)

INSTRUCTION = (
    "Analyze the scenario using the supplied official Python documentation. "
    "Separate documented facts from hypotheses, state uncertainty, explain "
    "trade-offs, and recommend validation without inventing measurements."
)

def make_record(
    record_id, title, scenario, url, section, source_title,
    documented_claim, summary, finding, cause, recommendation,
    rationale, assumption, tradeoff, tests, uncertainties
):
    return {
        "id": record_id,
        "task": "recommend_optimization",
        "category": "python_performance",
        "instruction": INSTRUCTION,
        "input": {
            "code": None,
            "context": {
                "title": title,
                "scenario": scenario,
                "source_reference": url,
                "source_type": "official_documentation",
                "source_section": section,
                "scenario_type": "constructed_diagnostic_example",
                "measurement_note": "No application-specific measurements supplied.",
                "review_status": "pending_review"
            },
            "evidence": [{
                "type": "official_documentation",
                "description": f"Official Python documentation: {section}.",
                "data": {
                    "source_url": url,
                    "source_title": source_title,
                    "documentation_version": "Python 3.14",
                    "section": section,
                    "documented_claim": documented_claim,
                    "actual_measurements_supplied": False
                },
                "measurement_status": "documented",
                "artifact_ref": f"data/source_docs/python314/{url.rsplit('/', 1)[-1]}.html"
            }]
        },
        "expected_output": {
            "summary": summary,
            "findings": [{
                "issue": finding,
                "severity": "low"
            }],
            "evidence": [{
                "claim": documented_claim,
                "evidence_index": 0,
                "interpretation": (
                    "This is a documentation-derived claim, not a measured "
                    "result for the scenario."
                )
            }],
            "likely_causes": [{
                "cause": cause,
                "confidence": "low",
                "rationale": (
                    "The scenario provides no application-specific measurements "
                    "or implementation details to confirm this hypothesis."
                )
            }],
            "recommendations": [{
                "action": recommendation,
                "rationale": rationale,
                "assumptions": [assumption]
            }],
            "tradeoffs": [{
                "recommendation": recommendation,
                "tradeoff": tradeoff
            }],
            "validation_steps": [
                {
                    "test": tests[0],
                    "success_criterion": "Functional behavior remains correct."
                },
                {
                    "test": tests[1],
                    "success_criterion": (
                        "Results are repeatable and the workload and environment "
                        "are recorded."
                    )
                }
            ],
            "uncertainty": uncertainties,
            "readiness": {
                "status": "conditional",
                "reasons": [
                    "Technical review remains pending.",
                    "Verify source provenance and applicable license and attribution terms.",
                    "Schema validity alone does not establish training suitability."
                ]
            }
        }
    }

records = [
    make_record(
        "PERF-0107",
        "Selecting a suitable collection",
        "A developer repeatedly counts hashable values and is considering a specialized container.",
        "https://docs.python.org/3.14/library/collections.html",
        "Counter objects; deque objects",
        "collections — Container datatypes",
        "Counter is a dict subclass designed for counting hashable objects; deque supports fast appends and pops at either end.",
        "Consider Counter for tallying hashable values and deque for queue-like work involving both ends. Measure the actual workload before claiming a performance improvement.",
        "A general-purpose container may not directly express the repeated operation.",
        "The implementation may be using a general-purpose container for a specialized operation.",
        "Choose a collection based on the operations required; test Counter for tallying and deque for suitable two-ended queue operations.",
        "The documented interfaces align with these use cases, but workload-specific performance must be checked.",
        "Required ordering and interface behavior remain compatible with the selected container.",
        "A data-structure change can affect ordering, interfaces, and memory use; performance gains are not guaranteed.",
        [
            "Run correctness tests for the changed collection usage.",
            "Benchmark the representative workload before and after the change using equivalent inputs."
        ],
        [
            "No code or measured results were supplied.",
            "The documentation does not quantify performance for this specific workload."
        ]
    ),
    make_record(
        "PERF-0108",
        "Processing data incrementally",
        "A developer wants to compose iteration steps without creating intermediate collections unnecessarily.",
        "https://docs.python.org/3.14/library/itertools.html",
        "Itertool Functions; Itertools Recipes",
        "itertools — Functions creating iterators for efficient looping",
        "The itertools module provides iterator building blocks for composing looping constructs.",
        "Consider iterator composition when the consumer can process values incrementally. Measure the actual pipeline because memory and runtime effects depend on implementation and consumption.",
        "The pipeline may materialize intermediate collections that are not required by its consumer.",
        "Intermediate collections may be created between stages even when incremental consumption is possible.",
        "Inspect the pipeline and use itertools building blocks where the downstream consumer can consume an iterator directly.",
        "Incremental processing can avoid unnecessary intermediate collections when compatible with the workload.",
        "The consumer can process values incrementally and required ordering and error behavior are preserved.",
        "Iterators may be single-pass and can defer work or errors until consumption; repeated traversal may require materialization.",
        [
            "Test empty, small, and representative inputs, including repeated-traversal cases.",
            "Measure elapsed time and memory for both implementations on the same workload."
        ],
        [
            "No implementation, allocation trace, or timing data was supplied.",
            "Memory savings depend on the full pipeline and whether results are later materialized."
        ]
    ),
    make_record(
        "PERF-0109",
        "Caching repeated function results",
        "A developer suspects a function is called repeatedly with the same arguments and is considering caching results.",
        "https://docs.python.org/3.14/library/functools.html",
        "cache; lru_cache",
        "functools — Higher-order functions and operations on callable objects",
        "functools.cache provides a lightweight unbounded function cache; functools also documents lru_cache.",
        "Caching may avoid repeated computation for repeated keys, but correctness, cache hit rate, and memory growth must be evaluated in the actual workload.",
        "Repeated calls with identical arguments may offer a caching opportunity.",
        "The function may recompute results for repeated argument combinations.",
        "Check whether results can safely be reused for identical cache keys; measure hit behavior and memory use, and consider a bounded cache when appropriate.",
        "Caching is useful only when its saved work outweighs lookup and storage costs and cached results remain valid.",
        "The function's result is safe to reuse for the same key and changing external state does not invalidate it unexpectedly.",
        "Caching adds memory and lookup overhead; stale results or unbounded growth can outweigh saved computation.",
        [
            "Test repeated arguments and scenarios involving changes in relevant state.",
            "Measure runtime, cache hit behavior, and memory growth on a representative workload."
        ],
        [
            "No profiling evidence or repeated-call counts were supplied.",
            "Cache suitability depends on function semantics, key cardinality, and memory constraints."
        ]
    )
]

OUT_DIR.mkdir(parents=True, exist_ok=True)
candidates_path = OUT_DIR / "candidates.jsonl"
manifest_path = OUT_DIR / "manifest.csv"
report_path = OUT_DIR / "validation_report.txt"

# Do not overwrite an existing candidate file.
if candidates_path.exists():
    raise SystemExit(
        f"STOP: {candidates_path} already exists. Inspect it before overwriting."
    )

errors = []
for record in records:
    errors.extend(
        f"{record['id']} at {list(error.path)}: {error.message}"
        for error in validator.iter_errors(record)
    )

if errors:
    print("SCHEMA VALIDATION FAILED")
    print("\n".join(errors))
    raise SystemExit(1)

with candidates_path.open("w", encoding="utf-8", newline="\n") as file:
    for record in records:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")

manifest_rows = [
    [
        "PERF-0107", "official_documentation",
        "https://docs.python.org/3.14/library/collections.html",
        "verify applicable PSF documentation license and attribution terms",
        "documented", "", "pending_review", "",
        "Technical, provenance, and license review pending.", "unassigned"
    ],
    [
        "PERF-0108", "official_documentation",
        "https://docs.python.org/3.14/library/itertools.html",
        "verify applicable PSF documentation license and attribution terms",
        "documented", "", "pending_review", "",
        "Technical, provenance, and license review pending.", "unassigned"
    ],
    [
        "PERF-0109", "official_documentation",
        "https://docs.python.org/3.14/library/functools.html",
        "verify applicable PSF documentation license and attribution terms",
        "documented", "", "pending_review", "",
        "Technical, provenance, and license review pending.", "unassigned"
    ]
]

with manifest_path.open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.writer(file)
    writer.writerow([
        "id", "source_type", "source_reference", "license",
        "measurement_status", "environment_ref", "verification_status",
        "reviewer", "review_notes", "split"
    ])
    writer.writerows(manifest_rows)

report = [
    "Batch 003 validation report",
    "Records written: 3",
    "Schema validation: PASS",
    "Main candidate dataset modified: NO",
    "Main manifest modified: NO",
    "Training split assigned: NO",
    "Technical and license review: PENDING",
    "IDs: PERF-0107, PERF-0108, PERF-0109"
]
report_path.write_text("\n".join(report) + "\n", encoding="utf-8")

print("\n".join(report))
print(f"\nOutput directory: {OUT_DIR}")
