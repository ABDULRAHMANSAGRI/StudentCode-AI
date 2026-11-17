import csv, json
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "configs" / "dataset_schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)
OUT = ROOT / "data" / "staging" / "python_docs_batch_004"
DOCS = ROOT / "data" / "source_docs" / "python314"

# 24 constructed candidate scenarios. Verify each claim against its source HTML
# before approving any record for training.
ITEMS = [
("PERF-0110","Choosing a membership data structure","Repeated membership checks scan a list many times.","time-complexity","Sequence types; Set types","List membership is linear in list length; set membership is average-case constant time with a worst-case linear caveat.","If ordering and duplicate behavior are not required, compare a set-based approach and include set-construction cost."),
("PERF-0111","Interpreting dictionary complexity","A design review treats dictionary lookup as constant time in every possible case.","time-complexity","Mapping types â€” dict","Dictionary operations are average-case constant time, with worst-case linear behavior noted in the complexity reference.","Document the average-case expectation and test representative workloads; do not present it as a hard guarantee."),
("PERF-0112","Avoiding repeated linear searches","A stable collection is searched repeatedly for membership inside a loop.","time-complexity","Sequence types; Set types","List membership is linear; set membership is average-case constant time, with a worst-case linear caveat.","Consider constructing a set once if values are hashable and set semantics preserve correctness; benchmark total cost."),
("PERF-0113","Separating setup from timed work","A benchmark builds its test input inside the timed statement, though the goal is to measure only the operation.","timeit","Basic Examples","timeit supports separating setup code from the statement being timed.","Choose the timing boundary deliberately and keep input preparation consistent between alternatives."),
("PERF-0114","Accounting for garbage collection","A microbenchmark result differs from production behavior, but the benchmark's garbage-collection configuration was not recorded.","timeit","Note","The timeit documentation notes that garbage collection is disabled by default during timing.","If GC matters to the workload, benchmark with an explicitly documented configuration representative of the question."),
("PERF-0115","Avoiding unsupported microbenchmark conclusions","A tiny benchmark shows a small difference and the team declares a production-wide improvement.","timeit","Examples; note","timeit measures the code and workload supplied; results depend on what is measured.","Treat the result as a focused measurement and validate with representative end-to-end tests before making a production claim."),
("PERF-0116","Finding expensive functions","An application is slow but the developer has no evidence identifying where time is attributed.","profile","The Python Profilers","cProfile provides deterministic profiling information about function execution.","Profile a representative run before choosing an optimization; use a separate benchmark to compare performance."),
("PERF-0117","Distinguishing profiling from benchmarking","A developer uses profiler timing values as exact, unbiased benchmark results.","profile","The Python Profilers","Profiling overhead affects execution time, so profiling is not a substitute for unbiased benchmarking.","Use profiling to locate candidate bottlenecks, then compare versions with a controlled benchmark."),
("PERF-0118","Interpreting cumulative profile time","A function has high cumulative time and the team assumes all that time is spent in its own body.","profile","Profiler statistics","Profiler statistics distinguish cumulative time from time spent in the function itself.","Inspect cumulative time, internal time, call counts, and callers/callees before deciding what to optimize."),
("PERF-0119","Starting memory tracing early","Memory tracing starts after the application has already allocated the objects being investigated.","tracemalloc","The tracemalloc module","Snapshots do not include allocations made before tracing starts.","Start tracing before the target workload or limit conclusions explicitly to allocations made after tracing begins."),
("PERF-0120","Comparing memory snapshots","A developer has snapshots from two phases and wants to investigate allocation changes.","tracemalloc","Snapshot objects; comparing snapshots","tracemalloc supports taking and comparing snapshots of traced allocations.","Compare snapshots at consistent workload phases and investigate allocation differences rather than assuming every difference is a leak."),
("PERF-0121","Avoiding claims from one memory snapshot","One memory snapshot is used to conclude that a service leaks memory.","tracemalloc","Snapshot objects","tracemalloc can trace allocations and compare snapshots over time.","Repeat comparable workload cycles and check whether growth persists after expected cleanup before claiming a leak."),
("PERF-0122","Using Counter for frequency counting","A program manually implements repeated counting of hashable values.","collections","Counter objects","Counter is a dict subclass designed for counting hashable objects.","Consider Counter when its counting behavior matches the required output; benchmark only if performance is the concern."),
("PERF-0123","Choosing deque for two-ended operations","A queue-like workload frequently appends and removes values at both ends.","collections","deque objects","deque supports fast appends and pops at either end.","Consider deque for two-ended queue operations and test ordering and interface requirements."),
("PERF-0124","Reviewing repeated front removal","A program repeatedly removes the first element from a list to process a queue.","time-complexity","Mutable sequence types; list operations","The complexity reference documents the cost characteristics of list operations.","Consider a queue-oriented container such as deque if its semantics fit, then measure the full workload."),
("PERF-0125","Understanding iterator consumption","A pipeline expects to traverse the same iterator multiple times.","itertools","Itertool Functions","itertools provides iterator-building blocks for composing looping constructs.","Confirm whether the iterator is reusable; redesign for one-pass consumption or materialize only when repeated traversal is required."),
("PERF-0126","Handling deferred iterator work","An iterator pipeline is constructed quickly but errors appear when its values are consumed.","itertools","Itertool Functions; Itertools Recipes","Iterator-based processing composes iteration steps and actual work occurs as values are consumed.","Test and time the full consumption path, not only iterator construction."),
("PERF-0127","Avoiding unnecessary materialization","A pipeline converts an iterator to a list even though the next stage only loops once.","itertools","Itertool Functions","itertools provides iterator building blocks for composing loops and efficient iteration.","Pass an iterator through when one-pass consumption is sufficient; materialize only for reuse, indexing, or persistence."),
("PERF-0128","Evaluating unbounded cache growth","A service considers caching results for a function with many possible argument combinations.","functools","cache; lru_cache","functools.cache is an unbounded cache; functools also provides lru_cache.","Measure key cardinality, reuse, and memory; consider a bounded cache when unbounded retention is unsuitable."),
("PERF-0129","Checking cache validity","A cached function depends on external state that can change while the process is running.","functools","cache; lru_cache","Caching decorators reuse results for matching calls, so suitability depends on function semantics.","Define cache validity and invalidation behavior, or avoid caching if changing dependencies cannot be represented safely."),
("PERF-0130","Checking whether caching is worthwhile","A developer wants to add caching without knowing how often arguments repeat.","functools","cache; lru_cache","functools provides cache decorators, including unbounded and LRU cache variants.","Measure repeated-key frequency, saved computation, and memory before introducing a cache."),
("PERF-0131","Benchmarking equivalent inputs","Two implementations are benchmarked with different input preparation and data sizes.","timeit","Basic Examples","timeit measures the code and workload supplied.","Use equivalent inputs and explicitly decide whether setup belongs inside the timed region."),
("PERF-0132","Comparing allocation phases","An investigation lacks a baseline snapshot from before the phase where memory appears to grow.","tracemalloc","Snapshot objects; comparing snapshots","tracemalloc can take snapshots and compare traced allocation differences.","Repeat the workload with tracing already active and snapshots at consistent phase boundaries."),
("PERF-0133","Choosing representative benchmark inputs","A function is benchmarked only with empty input and the result is extrapolated to large workloads.","timeit","Basic Examples; command-line interface","Benchmark results depend on the code and workload supplied.","Test empty, small, and representative input sizes; record environment and avoid extrapolating from one trivial case."),
]

TITLES = {
"time-complexity": "Time complexity of Python containers",
"timeit": "timeit â€” Measure execution time of small code snippets",
"profile": "The Python Profilers",
"tracemalloc": "tracemalloc â€” Trace memory allocations",
"collections": "collections â€” Container datatypes",
"itertools": "itertools â€” Functions creating iterators for efficient looping",
"functools": "functools â€” Higher-order functions and operations on callable objects",
}
URLS = {k: f"https://docs.python.org/3.14/library/{k}.html" for k in TITLES}

def make_record(item):
    rid, title, scenario, source, section, claim, recommendation = item
    url = URLS[source]
    return {
        "id": rid,
        "task": "recommend_optimization",
        "category": "python_performance",
        "instruction": (
            "Analyze the scenario using the supplied official Python documentation. "
            "Separate documented facts from hypotheses, state uncertainty, explain "
            "trade-offs, and recommend validation without inventing measurements."
        ),
        "input": {
            "code": None,
            "context": {
                "title": title, "scenario": scenario,
                "source_reference": url, "source_type": "official_documentation",
                "source_section": section,
                "scenario_type": "constructed_diagnostic_example",
                "measurement_note": "No application-specific measurements supplied.",
                "review_status": "pending_review"
            },
            "evidence": [{
                "type": "official_documentation",
                "description": f"Official Python documentation: {section}.",
                "data": {
                    "source_url": url, "source_title": TITLES[source],
                    "documentation_version": "Python 3.14", "section": section,
                    "documented_claim": claim,
                    "actual_measurements_supplied": False
                },
                "measurement_status": "documented",
                "artifact_ref": f"data/source_docs/python314/{source}.html"
            }]
        },
        "expected_output": {
            "summary": recommendation,
            "findings": [{"issue": title, "severity": "low"}],
            "evidence": [{
                "claim": claim, "evidence_index": 0,
                "interpretation": "Documentation-derived claim, not a measured result for this scenario."
            }],
            "likely_causes": [{
                "cause": "The scenario may involve the described performance concern.",
                "confidence": "low",
                "rationale": "No application-specific measurements or implementation details were supplied."
            }],
            "recommendations": [{
                "action": recommendation,
                "rationale": "The documentation informs the choice, but the scenario must be tested before asserting a performance benefit.",
                "assumptions": ["The documented behavior and interface fit the actual application."]
            }],
            "tradeoffs": [{
                "recommendation": recommendation,
                "tradeoff": "Changes may affect memory, semantics, measurement scope, or implementation complexity; performance gains are not guaranteed."
            }],
            "validation_steps": [
                {"test": "Test functional correctness, including relevant edge cases.",
                 "success_criterion": "Functional behavior remains correct."},
                {"test": "Measure a representative workload with equivalent inputs and record the environment.",
                 "success_criterion": "Results are repeatable and the workload and environment are recorded."}
            ],
            "uncertainty": [
                "No application-specific measurements were supplied.",
                "The documented behavior does not establish a workload-specific performance improvement."
            ],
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

candidate_path = OUT / "candidates.jsonl"
if candidate_path.exists():
    raise SystemExit(f"STOP: {candidate_path} already exists; inspect it before overwriting.")
if len(ITEMS) != 24 or len({x[0] for x in ITEMS}) != len(ITEMS):
    raise SystemExit("STOP: expected 24 unique candidate IDs.")

for _, _, _, source, *_ in ITEMS:
    if not (DOCS / f"{source}.html").exists():
        raise SystemExit(f"STOP: source HTML missing: {DOCS / (source + '.html')}")

existing_ids = set()
for path in (ROOT / "data" / "staging").glob("python_docs_batch_*/candidates.jsonl"):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            existing_ids.add(json.loads(line)["id"])
duplicates = existing_ids.intersection(x[0] for x in ITEMS)
if duplicates:
    raise SystemExit("STOP: duplicate IDs: " + ", ".join(sorted(duplicates)))

records = [make_record(x) for x in ITEMS]
errors = [
    f"{r['id']} at {list(e.path)}: {e.message}"
    for r in records for e in VALIDATOR.iter_errors(r)
]
if errors:
    print("SCHEMA VALIDATION FAILED\n" + "\n".join(errors))
    raise SystemExit(1)

OUT.mkdir(parents=True, exist_ok=True)
with candidate_path.open("w", encoding="utf-8", newline="\n") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

with (OUT / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["id","source_type","source_reference","license","measurement_status","environment_ref","verification_status","reviewer","review_notes","split"])
    for rid, _, _, source, *_ in ITEMS:
        writer.writerow([rid,"official_documentation",URLS[source],
                         "verify applicable PSF documentation license and attribution terms",
                         "documented","","pending_review","",
                         "Technical, provenance, and license review pending.","unassigned"])

report = [
    "Batch 004 validation report", f"Records written: {len(records)}",
    "Schema validation: PASS", "Duplicate ID check: PASS",
    "Source HTML existence check: PASS", "Main candidate dataset modified: NO",
    "Main manifest modified: NO", "Training split assigned: NO",
    "Technical and license review: PENDING",
    "IDs: " + ", ".join(x[0] for x in ITEMS),
    "Review every claim against the referenced local HTML before approval."
]
(OUT / "validation_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
print("\n".join(report))
print(f"\nOutput directory: {OUT}")
