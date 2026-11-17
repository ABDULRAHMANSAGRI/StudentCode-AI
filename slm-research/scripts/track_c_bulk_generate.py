
import csv
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator


# --------------------------------------------------
# PATHS AND CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SCHEMA = ROOT / "configs" / "dataset_schema.json"

OUT = DATA / "final_track_c"
JSONL = OUT / "track_c_candidates.jsonl"
MANIFEST = OUT / "track_c_manifest.csv"
REPORT = OUT / "track_c_generation_report.json"

TARGETS = {
    "C01_execution_profiling": 100,
    "C02_function_profiling": 100,
    "C03_memory_profiling": 100,
    "C04_django_query_profiling": 150,
}

SIZES = [
    100, 250, 500, 1000, 2500,
    5000, 10000, 20000, 50000, 100000
]


# --------------------------------------------------
# TASK TEMPLATES
# --------------------------------------------------

BANKS = {

    # C01: EXECUTION PROFILING
    "C01_execution_profiling": [

        (
            "List membership",
            "Repeated membership checks use a list.",
            "items = list(range({n}))\n"
            "queries = range(0, {n}, 10)\n"
            "found = [x for x in queries if x in items]",
            "List membership can scan O(n) elements. "
            "A set offers average O(1) lookup but requires "
            "construction time and additional memory.",
            "Compare list and set lookup with equivalent inputs. "
            "Include set construction if it occurs in the real request path."
        ),

        (
            "FIFO queue",
            "A list is repeatedly used as a FIFO queue.",
            "queue = list(range({n}))\n"
            "while queue:\n"
            "    item = queue.pop(0)",
            "Removing index zero shifts the remaining list elements. "
            "collections.deque is designed for efficient operations "
            "at both ends.",
            "Compare deque and list implementations and assert "
            "identical FIFO output."
        ),

        (
            "String concatenation",
            "A large string is built by repeated immutable concatenation.",
            "parts = [str(i) for i in range({n})]\n"
            "result = ''\n"
            "for part in parts:\n"
            "    result += part",
            "Repeated immutable concatenation may copy accumulated "
            "content. str.join is often preferable when pieces "
            "are already collected.",
            "Compare output equality and timings for concatenation "
            "and join at representative sizes."
        ),

        (
            "Repeated sorting",
            "The same values are sorted repeatedly.",
            "values = list(range({n}, 0, -1))\n"
            "results = [sorted(values)[0] for _ in range(5)]",
            "Repeated sorting may be unnecessary if the input is "
            "unchanged. Computing min or reusing a sorted result "
            "may be more appropriate.",
            "Verify the required ordering and compare equivalent operations."
        ),

        (
            "Repeated parsing",
            "Identical JSON text is parsed for every item.",
            "import json\n"
            "text = '{{\"enabled\": true, \"limit\": 10}}'\n"
            "results = [json.loads(text) for _ in range({n})]",
            "Repeated parsing of identical configuration may be "
            "avoidable by parsing once and safely reusing the result.",
            "Compare outputs and measure parse-once versus "
            "parse-per-item under the real lifecycle."
        ),
    ],

    # C02: FUNCTION PROFILING
    "C02_function_profiling": [

        (
            "Nested loops",
            "A function compares every pair of values.",
            "def count_pairs(values):\n"
            "    count = 0\n"
            "    for a in values:\n"
            "        for b in values:\n"
            "            if a == b:\n"
            "                count += 1\n"
            "    return count\n"
            "result = count_pairs(list(range({n})))",
            "The nested iteration performs quadratic work. "
            "Confirm that all pair comparisons are required "
            "before changing the algorithm.",
            "Profile call counts and compare an equivalent "
            "algorithm on representative input sizes."
        ),

        (
            "Recursive recomputation",
            "A recursive function recomputes overlapping subproblems.",
            "def fib(n):\n"
            "    if n < 2:\n"
            "        return n\n"
            "    return fib(n-1) + fib(n-2)\n"
            "result = fib({small})",
            "Naive recursive Fibonacci repeats subproblems. "
            "Iteration or memoization can reduce work with "
            "different memory and call overhead.",
            "Test equal outputs over a range of inputs and "
            "compare call counts and elapsed time."
        ),

        (
            "Repeated normalization",
            "The same normalization expression is evaluated twice per item.",
            "def process(items):\n"
            "    out = []\n"
            "    for item in items:\n"
            "        key = item.strip().lower()\n"
            "        out.append(key == item.strip().lower())\n"
            "    return out\n"
            "result = process([' Item '] * {n})",
            "Store the normalized value once if both uses "
            "need the same result.",
            "Verify output and side effects, then compare "
            "profiler call counts."
        ),

        (
            "Attribute lookup",
            "A hot loop repeatedly reads the same configuration attribute.",
            "class Config:\n"
            "    limit = 100\n"
            "n = Config()\n"
            "def process(values):\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        if value < n.limit:\n"
            "            total += value\n"
            "    return total\n"
            "result = process(range({n}))",
            "Repeated attribute lookup may appear in a profile, "
            "but local binding is only worthwhile if measurement "
            "shows a meaningful effect.",
            "Profile before and after and retain the change only "
            "if representative measurements improve."
        ),

        (
            "Invariant helper",
            "A helper recomputes a loop-invariant value for every item.",
            "def build_key(prefix):\n"
            "    return prefix.strip().lower()\n"
            "def process(items, prefix):\n"
            "    return [build_key(prefix) + str(x) for x in items]\n"
            "result = process(range({n}), ' REPORT ')",
            "The normalized prefix is invariant and can be "
            "computed once outside the loop.",
            "Compare outputs and profile helper call counts "
            "before and after hoisting."
        ),
    ],

    # C03: MEMORY PROFILING
    "C03_memory_profiling": [

        (
            "readlines materialization",
            "A file is read completely although each line is processed once.",
            "def process(path):\n"
            "    with open(path, encoding='utf-8') as f:\n"
            "        lines = f.readlines()\n"
            "    return sum(len(line) for line in lines)",
            "readlines materializes all lines. Iteration can reduce "
            "peak Python allocations when random access is unnecessary.",
            "Compare result equality and tracemalloc peak. "
            "Use process RSS separately if total process memory matters."
        ),

        (
            "Intermediate list",
            "An intermediate list is consumed only once.",
            "values = range({n})\n"
            "result = sum([x * 2 for x in values])",
            "A generator expression may reduce peak allocation "
            "for a one-pass consumer, with some execution overhead.",
            "Compare numeric results and peak traced allocation. "
            "Account for repeated iteration requirements."
        ),

        (
            "Unbounded cache",
            "A dictionary cache retains every computed result.",
            "cache = {{}}\n"
            "def calculate(key):\n"
            "    if key not in cache:\n"
            "        cache[key] = ('result-' + str(key)) * 4\n"
            "    return cache[key]\n"
            "for key in range({n}):\n"
            "    calculate(key)",
            "An unbounded cache can retain objects indefinitely. "
            "A bounded cache or explicit lifecycle may be necessary.",
            "Measure cache size and memory over realistic request "
            "sequences and test eviction behavior."
        ),

        (
            "Collection copies",
            "Several full copies of a collection are created.",
            "values = list(range({n}))\n"
            "a = values[:]\n"
            "b = values[:]\n"
            "c = values[:]\n"
            "result = len(a) + len(b) + len(c)",
            "Slicing creates copies. Avoid them when ownership "
            "and mutation requirements permit shared read-only access.",
            "Check mutation dependencies and compare peak memory "
            "while preserving behavior."
        ),

        (
            "Object retention",
            "A long-lived list retains processed objects unnecessarily.",
            "def process(count):\n"
            "    retained = []\n"
            "    for i in range(count):\n"
            "        obj = {{'id': i, 'payload': 'x' * 100}}\n"
            "        retained.append(obj)\n"
            "    return len(retained)\n"
            "result = process({n})",
            "Retaining every object increases live memory. "
            "Process incrementally if later access to all objects "
            "is unnecessary.",
            "Use tracemalloc snapshots and verify that streaming "
            "does not change required outputs."
        ),
    ],

    # C04: DJANGO QUERY PROFILING
    "C04_django_query_profiling": [

        (
            "ForeignKey N+1",
            "A loop accesses each student's department.",
            "students = Student.objects.all()\n"
            "for student in students:\n"
            "    print(student.department.name)",
            "ForeignKey access in a loop can cause N+1 queries. "
            "select_related can join a single-valued relation.",
            "Compare query counts and returned values with "
            "select_related('department') on the same database."
        ),

        (
            "ManyToMany N+1",
            "A loop accesses each student's courses.",
            "students = Student.objects.all()\n"
            "for student in students:\n"
            "    print(list(student.courses.all()))",
            "ManyToMany access in a loop can cause N+1 queries. "
            "prefetch_related fetches related rows separately.",
            "Compare query counts and ordered student-course "
            "values with prefetch_related('courses')."
        ),

        (
            "Reverse ForeignKey N+1",
            "A loop fetches students for each department.",
            "departments = Department.objects.all()\n"
            "for department in departments:\n"
            "    print(list(department.student_set.all()))",
            "Accessing a reverse ForeignKey collection per department "
            "can cause repeated queries. prefetch_related is "
            "appropriate to test.",
            "Compare query counts and returned sets with "
            "prefetch_related('student_set')."
        ),

        (
            "Combined relation loading",
            "A loop reads both a student's department and courses.",
            "students = Student.objects.all()\n"
            "for student in students:\n"
            "    print(student.department.name)\n"
            "    print(list(student.courses.all()))",
            "A ForeignKey and ManyToMany relation need different "
            "loading strategies. Combine select_related and "
            "prefetch_related.",
            "Compare baseline with select_related('department')"
            ".prefetch_related('courses') and verify identical results."
        ),

        (
            "Deferred field access",
            "A deferred ForeignKey field is accessed for each object.",
            "items = Student.objects.only('id')\n"
            "for student in items:\n"
            "    print(student.department_id)",
            "Accessing an omitted deferred field can trigger "
            "additional queries. Include fields actually used "
            "or measure the tradeoff.",
            "Compare query counts with and without department_id "
            "in only(), preserving the same output."
        ),

        (
            "Count then iterate",
            "A queryset is counted and then fully iterated.",
            "items = Student.objects.all()\n"
            "count = items.count()\n"
            "for item in items:\n"
            "    process(item)",
            "count() runs a separate COUNT query. If all rows "
            "are then evaluated, compare materializing once "
            "and using len, considering memory.",
            "Measure query count and memory and verify the "
            "same rows are processed."
        ),
    ],
}


# --------------------------------------------------
# FIND NEXT UNIQUE DATASET ID
# --------------------------------------------------

def next_id():
    highest = 0

    for path in DATA.rglob("*"):

        if not path.is_file():
            continue

        if path.suffix.lower() not in {".json", ".jsonl", ".csv"}:
            continue

        try:
            if path.suffix.lower() == ".json":

                obj = json.loads(
                    path.read_text(encoding="utf-8")
                )

                values = (
                    [obj.get("id")]
                    if isinstance(obj, dict)
                    else []
                )

            elif path.suffix.lower() == ".jsonl":

                values = []

                with path.open(encoding="utf-8") as file:
                    for line in file:
                        if not line.strip():
                            continue

                        obj = json.loads(line)

                        if isinstance(obj, dict):
                            values.append(obj.get("id"))

            else:

                with path.open(
                    encoding="utf-8-sig",
                    newline=""
                ) as file:

                    values = [
                        row[0]
                        for row in csv.reader(file)
                        if row
                    ]

            for value in values:

                match = (
                    re.fullmatch(r"PERF-(\d+)", value)
                    if isinstance(value, str)
                    else None
                )

                if match:
                    highest = max(
                        highest,
                        int(match.group(1))
                    )

        except Exception:
            # Ignore unrelated or malformed source files.
            continue

    return highest + 1


# --------------------------------------------------
# BUILD ONE DATASET RECORD
# --------------------------------------------------

def make_record(rid, group, idx, template, n):

    title, scenario, code_template, diagnosis, validation = template

    code = code_template.format(
        n=n,
        small=max(8, min(25, n // 100))
    )

    django = group == "C04_django_query_profiling"

    category = (
        "django_performance"
        if django
        else "python_performance"
    )

    evidence = [
        {
            "type": "synthetic_profiling_scenario",
            "description": (
                "Synthetic profiling scenario; "
                "no real measurement is supplied."
            ),
            "data": {
                "scenario_type": "synthetic",
                "input_size": n,
                "actual_measurement_supplied": False,
                "scenario_group": group,
            },
            "measurement_status": "synthetic",
            "artifact_ref": None,
        }
    ]

    context = {
        "scenario": scenario,
        "scenario_type": "synthetic",
        "input_size": n,
        "measurement_note": (
            "No measured timing, memory, CPU, "
            "or query count is claimed."
        ),
    }

    if django:
        context.update({
            "framework": "Django",
            "database": "not specified",
        })
    else:
        context.update({
            "language": "Python",
        })

    return {
        "id": rid,

        "task": (
            "interpret_evidence"
            if idx % 4 == 0
            else "diagnose"
        ),

        "category": category,

        "instruction": (
            f"{group}, scenario {idx + 1}: {scenario} "
            "Diagnose the likely performance concern. "
            "Separate facts from hypotheses, recommend a profiling "
            "or optimization step, and specify how to validate it. "
            "Do not invent measurements."
        ),

        "input": {
            "code": code,
            "context": context,
            "evidence": evidence,
        },

        "expected_output": {

            "summary": diagnosis,

            "findings": [
                {
                    "issue": f"{title}: {scenario}",
                    "severity": "medium",
                }
            ],

            "evidence": [
                {
                    "claim": (
                        "The supplied code and context describe "
                        "a synthetic scenario."
                    ),
                    "evidence_index": 0,
                    "interpretation": (
                        "This scenario does not establish actual "
                        "runtime, memory, or database measurements."
                    ),
                }
            ],

            "likely_causes": [
                {
                    "cause": diagnosis,
                    "confidence": "medium",
                    "rationale": (
                        "The mechanism is plausible from the code "
                        "pattern but must be profiled in the "
                        "target workload."
                    ),
                }
            ],

            "recommendations": [
                {
                    "action": diagnosis,
                    "rationale": (
                        "This addresses the described mechanism. "
                        "Verify behavior and impact before acceptance."
                    ),
                    "assumptions": [
                        "The scenario reflects the relevant application behavior.",
                        "Functional requirements and observable behavior "
                        "must remain unchanged.",
                    ],
                }
            ],

            "tradeoffs": [
                {
                    "recommendation": diagnosis,
                    "tradeoff": (
                        "The change may affect memory, readability, "
                        "complexity, query shape, or operational behavior."
                    ),
                }
            ],

            "validation_steps": [
                {
                    "test": validation,
                    "success_criterion": (
                        "Required behavior is preserved and the relevant "
                        "metric is measured under a representative workload."
                    ),
                },
                {
                    "test": (
                        "Repeat profiling and record environment, "
                        "input size, repetitions, and raw results."
                    ),
                    "success_criterion": (
                        "Results are reproducible and are not described "
                        "as measured until actually collected."
                    ),
                },
            ],

            "uncertainty": [
                "Synthetic scenario, not a real incident.",
                "No measured performance result is supplied.",
                "The best optimization depends on workload "
                "and correctness constraints.",
            ],

            "readiness": {
                "status": "not_assessed",
                "reasons": [
                    "Synthetic profiling task; no real benchmark evidence supplied.",
                    "Technical and human review pending.",
                ],
            },
        },
    }


# --------------------------------------------------
# MAIN GENERATION PROCESS
# --------------------------------------------------

def main():

    if not SCHEMA.exists():
        raise FileNotFoundError(
            f"Dataset schema not found: {SCHEMA}"
        )

    if JSONL.exists() or MANIFEST.exists() or REPORT.exists():
        raise FileExistsError(
            f"Output already exists: {OUT}. "
            "Move or rename the existing output before regenerating."
        )

    schema = json.loads(
        SCHEMA.read_text(encoding="utf-8")
    )

    validator = Draft202012Validator(schema)

    OUT.mkdir(parents=True, exist_ok=True)

    serial = next_id()

    records = []
    manifest = []
    counts = {}

    for group, target in TARGETS.items():

        bank = BANKS[group]
        counts[group] = 0

        for i in range(target):

            template = bank[i % len(bank)]

            n = SIZES[
                (i // len(bank)) % len(SIZES)
            ]

            rid = f"PERF-{serial:04d}"
            serial += 1

            record = make_record(
                rid,
                group,
                i,
                template,
                n
            )

            errors = list(
                validator.iter_errors(record)
            )

            if errors:

                details = "; ".join(
                    f"{list(error.absolute_path)}: {error.message}"
                    for error in errors
                )

                raise ValueError(
                    f"{rid} schema errors: {details}"
                )

            records.append(record)

            manifest.append([
                rid,
                record["category"],
                "synthetic",
                group,
                "pending_technical_review",
            ])

            counts[group] += 1

    # Write JSONL
    with JSONL.open(
        "w",
        encoding="utf-8",
        newline="\n"
    ) as file:

        for record in records:
            file.write(
                json.dumps(
                    record,
                    ensure_ascii=False
                ) + "\n"
            )

    # Write manifest
    with MANIFEST.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "id",
            "category",
            "evidence_status",
            "track_c_subcategory",
            "review_status",
        ])

        writer.writerows(manifest)

    # Write generation report
    report = {
        "total_generated": len(records),
        "target": sum(TARGETS.values()),
        "schema_valid": len(records),
        "schema_invalid": 0,
        "evidence_status": "synthetic",
        "training_approval": (
            "pending_technical_and_human_review"
        ),
        "subcategory_counts": counts,
        "note": (
            "These are synthetic profiling reasoning tasks, "
            "not measured benchmarks. Existing measured records "
            "were not copied or modified."
        ),
    }

    REPORT.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    # Final summary
    print("\n======================================")
    print("TRACK C BULK GENERATION COMPLETE")
    print("======================================")

    print("Generated:", len(records))
    print("Schema valid:", len(records))
    print("Schema invalid: 0")

    for group, count in counts.items():
        print(f"{group}: {count}")

    print("\nAll generated records are labelled synthetic.")
    print("Original data unchanged.")
    print("\nOutput files:")

    print(JSONL.relative_to(ROOT))
    print(MANIFEST.relative_to(ROOT))
    print(REPORT.relative_to(ROOT))

    print("\nTraining approval: PENDING")
    print("======================================")


if __name__ == "__main__":
    main()
