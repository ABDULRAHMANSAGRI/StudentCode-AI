import csv
import json
import re
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SCHEMA = ROOT / "configs" / "dataset_schema.json"
OUT = DATA / "final_track_d"
JSONL = OUT / "track_d_candidates.jsonl"
MANIFEST = OUT / "track_d_manifest.csv"
REPORT = OUT / "track_d_generation_report.json"

TARGETS = {
    "D01_python_code_understanding": 100,
    "D02_python_issue_analysis": 100,
    "D03_dsa_complexity": 100,
    "D07_django_project_understanding": 100,
    "D08_django_orm_analysis": 60,
    "D09_django_n_plus_one": 60,
    "D10_django_query_optimization": 60,
    "D11_django_query_count_analysis": 20,
    "D12_student_code_review": 100,
    "D13_code_improvement": 100,
    "D14_student_friendly_explanations": 100,
    "D15_project_assessment": 50,
    "D16_structured_report_content": 50,
}
SIZES = [5, 10, 20, 50, 100, 250, 500, 1000, 2500, 5000]

# title, scenario, code, explanation, validation, category, task
BANKS = {
"D01_python_code_understanding": [
("List comprehension", "The code squares each number.", "numbers = list(range({n}))\nsquares = [x * x for x in numbers]", "The code creates a list containing the square of every input number.", "Check the output length and compare each value with x * x.", "python_performance", "diagnose"),
("Dictionary lookup", "The code retrieves a value using a dictionary key.", "prices = {'pen': 10, 'book': 50}\nprice = prices.get('book')", "Dictionary lookup retrieves a value by key. get() returns None for a missing key unless a default is supplied.", "Test an existing key and a missing key.", "python_performance", "diagnose"),
("File context manager", "The code reads a file using a context manager.", "def read_text(path):\n    with open(path, encoding='utf-8') as f:\n        return f.read()", "The with statement closes the file automatically when the block finishes.", "Test a valid file and confirm it closes after reading.", "python_performance", "diagnose"),
("Exception handling", "The function handles invalid integer input.", "def to_number(value):\n    try:\n        return int(value)\n    except ValueError:\n        return None", "The function returns an integer when conversion succeeds and None when conversion fails.", "Test valid numeric text and invalid text.", "python_performance", "diagnose"),
("Class and instance", "The code creates a Student object with an instance attribute.", "class Student:\n    def __init__(self, name):\n        self.name = name\nstudent = Student('Asha')\nresult = student.name", "The constructor stores the name on the object, and the final line reads it.", "Create two objects with different names and confirm their values remain separate.", "python_performance", "diagnose"),
],
"D02_python_issue_analysis": [
("Mutable default", "A function uses a list as a default argument.", "def add_item(item, items=[]):\n    items.append(item)\n    return items", "The default list is created once and shared across calls that omit the argument.", "Call twice without passing a list and test a None-default fix.", "diagnostic_reasoning", "diagnose"),
("Shadowed built-in", "A variable uses the name of a Python built-in.", "list = [1, 2, 3]\nvalues = list(range(3))", "The variable list shadows the built-in, so the later call tries to call a list object.", "Rename the variable and rerun the code.", "diagnostic_reasoning", "diagnose"),
("Unsafe dictionary access", "The code assumes a dictionary key always exists.", "user = {'name': 'Ravi'}\nemail = user['email']", "Direct indexing raises KeyError when the key is absent.", "Test missing-key behavior and choose a default or validation rule.", "diagnostic_reasoning", "diagnose"),
("Off-by-one range", "The loop does not include the stop value.", "values = []\nfor number in range(1, 5):\n    values.append(number)", "range(1, 5) produces 1, 2, 3, and 4; the stop value is excluded.", "Compare the sequence with the required boundary.", "diagnostic_reasoning", "diagnose"),
("Resource cleanup", "The code opens a file without explicit cleanup.", "file = open('input.txt', encoding='utf-8')\ncontent = file.read()", "The snippet does not explicitly close the file. A context manager provides more reliable cleanup.", "Use a with block and test normal and exception paths.", "diagnostic_reasoning", "diagnose"),
],
"D03_dsa_complexity": [
("Single loop", "The algorithm visits every input element once.", "def total(values):\n    result = 0\n    for value in values:\n        result += value\n    return result", "The loop performs work proportional to input length: O(n).", "Count iterations as input size increases.", "python_performance", "diagnose"),
("Nested loops", "The algorithm compares every pair of elements.", "def pairs(values):\n    count = 0\n    for a in values:\n        for b in values:\n            count += a <= b\n    return count", "Two full nested loops perform about n squared comparisons: O(n^2).", "Count comparisons for increasing input sizes.", "python_performance", "diagnose"),
("Binary search", "The algorithm halves a sorted search interval each step.", "def search(a, target):\n    low, high = 0, len(a)-1\n    while low <= high:\n        mid = (low+high)//2\n        if a[mid] == target: return mid\n        if a[mid] < target: low = mid+1\n        else: high = mid-1\n    return -1", "Binary search on sorted input halves the remaining interval and takes O(log n) time.", "Test present and absent values and count iterations.", "python_performance", "diagnose"),
("Set membership", "The algorithm builds a set and checks membership.", "allowed = set(range({n}))\nchecks = [x in allowed for x in range({n})]", "Set membership is average O(1), while set construction costs O(n) time and memory.", "Compare the complete workload, including set construction.", "python_performance", "diagnose"),
("Sorting", "The algorithm sorts an input collection.", "values = list(range({n}, 0, -1))\nvalues.sort()", "Python sorting is generally O(n log n) for comparison-based sorting.", "Check sorted output and measure increasing input sizes.", "python_performance", "diagnose"),
],
"D07_django_project_understanding": [
("URL to view", "A URL pattern routes a request to a Django view.", "from django.urls import path\nfrom . import views\nurlpatterns = [path('students/', views.student_list, name='student-list')]", "The URL pattern connects students/ to the student_list view.", "Request the route and confirm the intended view handles it.", "django_performance", "diagnose"),
("Model relationship", "A Student model links to Department with a foreign key.", "class Department(models.Model):\n    name = models.CharField(max_length=100)\nclass Student(models.Model):\n    name = models.CharField(max_length=100)\n    department = models.ForeignKey(Department, on_delete=models.CASCADE)", "Each student references one department; a department may have multiple students.", "Create related objects and test forward and reverse access.", "django_performance", "diagnose"),
("Queryset filtering", "A view filters active records.", "def active_students(request):\n    students = Student.objects.filter(active=True)\n    return render(request, 'students/list.html', {'students': students})", "The view creates a lazy QuerySet for active students and passes it to the template.", "Check inactive students are excluded and observe when the QuerySet is evaluated.", "django_performance", "diagnose"),
("Pagination", "A view divides a large result set into pages.", "from django.core.paginator import Paginator\ndef student_page(request):\n    p = Paginator(Student.objects.order_by('id'), 25)\n    page = p.get_page(request.GET.get('page'))\n    return render(request, 'students/list.html', {'page': page})", "Paginator limits displayed records per page; stable ordering makes page boundaries predictable.", "Test first, middle, last, missing, and invalid page values.", "django_performance", "diagnose"),
("Serializer", "A serializer converts model data into API-friendly data.", "class StudentSerializer(serializers.ModelSerializer):\n    class Meta:\n        model = Student\n        fields = ['id', 'name', 'department']", "The serializer exposes selected model fields in the API representation.", "Serialize a sample object and check output fields.", "django_performance", "diagnose"),
],
"D08_django_orm_analysis": [
("Filter and exclude", "The queryset selects active students except names beginning with Test.", "students = Student.objects.filter(active=True).exclude(name__startswith='Test')", "The queryset represents the requested filter and is normally lazy until evaluated.", "Compare returned primary keys with the expected set.", "django_performance", "diagnose"),
("Aggregate", "The queryset calculates an average score.", "from django.db.models import Avg\nresult = Student.objects.aggregate(average=Avg('score'))", "aggregate() evaluates the queryset and returns a dictionary containing the average.", "Compare with an independently calculated average, including empty-table behavior.", "django_performance", "interpret_evidence"),
("Annotate", "The queryset adds a student count to each department.", "from django.db.models import Count\ndepartments = Department.objects.annotate(student_count=Count('student'))", "annotate() adds an aggregate to each result; the relationship name must match the model.", "Compare counts with actual related rows and inspect SQL.", "django_performance", "diagnose"),
("Values", "The query retrieves only selected fields.", "rows = Student.objects.values('id', 'name')", "values() returns dictionaries containing requested fields rather than model instances.", "Check returned keys and ensure callers do not expect model methods.", "django_performance", "diagnose"),
("Bulk update", "The query updates matching rows in one operation.", "updated = Student.objects.filter(active=False).update(active=True)", "update() performs a direct SQL update and does not call each model's save method.", "Check updated row count and whether save signals or custom save logic are needed.", "django_performance", "diagnose"),
],
"D09_django_n_plus_one": [
("ForeignKey access", "A loop reads a department for every student.", "students = Student.objects.all()\nfor s in students:\n    print(s.department.name)", "Related ForeignKey access in a loop may create one extra query per student; select_related() can load the relation in the original query.", "Capture query counts before and after select_related('department') and compare output.", "django_performance", "diagnose"),
("ManyToMany access", "A loop reads courses for every student.", "students = Student.objects.all()\nfor s in students:\n    print(list(s.courses.all()))", "Accessing a ManyToMany collection in a loop may cause repeated queries; prefetch_related() can fetch related rows separately.", "Compare query counts and related objects before and after prefetch_related('courses').", "django_performance", "diagnose"),
("Reverse relation", "A loop retrieves students for each department.", "departments = Department.objects.all()\nfor d in departments:\n    print(list(d.student_set.all()))", "Repeated reverse-relation access may create an N+1 pattern; prefetch_related() can load collections in advance.", "Compare query counts and returned IDs with prefetch_related('student_set').", "django_performance", "diagnose"),
],
"D10_django_query_optimization": [
("select_related", "A page needs each student's department name.", "students = Student.objects.select_related('department')\nfor s in students:\n    print(s.department.name)", "select_related() joins single-valued ForeignKey or OneToOne relationships to reduce extra queries.", "Compare query count and returned names with the original version.", "django_performance", "recommend_optimization"),
("prefetch_related", "A page needs each student's courses.", "students = Student.objects.prefetch_related('courses')\nfor s in students:\n    print(list(s.courses.all()))", "prefetch_related() fetches many-valued relationships separately and joins them in Python.", "Compare query count, results, and memory use.", "django_performance", "recommend_optimization"),
("Only required fields", "The page uses only a few fields from each row.", "students = Student.objects.only('id', 'name')", "only() defers other fields, but accessing a deferred field later may cause extra queries.", "Check fields used by the page and compare query count.", "django_performance", "recommend_optimization"),
("Exists check", "The code only needs to know whether a matching row exists.", "has_students = Student.objects.filter(active=True).exists()", "exists() is designed for existence checks and avoids retrieving all matching model objects.", "Compare the boolean result and query behavior with full queryset evaluation.", "django_performance", "recommend_optimization"),
],
"D11_django_query_count_analysis": [
("Query count growth", "A page loads students and accesses one department per student.", "students = Student.objects.all()\nfor s in students:\n    _ = s.department.name", "If each department access triggers a query, query count can grow with the number of students.", "Record query counts for several student counts and compare with select_related().", "performance_evidence", "interpret_evidence"),
("Prefetch query count", "A page loads students and courses using prefetch_related.", "students = Student.objects.prefetch_related('courses')\nfor s in students:\n    list(s.courses.all())", "This simple access commonly uses one query for students and another for courses; exact behavior depends on query shape.", "Capture actual SQL count and verify expected courses are present.", "performance_evidence", "interpret_evidence"),
],
"D12_student_code_review": [
("Input validation", "A function accepts a value without checking its type or range.", "def set_age(age):\n    return {'age': age}", "A review should clarify the expected type and valid range before adding validation.", "Test valid, negative, string, and boundary values against requirements.", "diagnostic_reasoning", "diagnose"),
("Repeated database access", "A loop queries the database once for each submitted ID.", "names = []\nfor sid in student_ids:\n    student = Student.objects.get(id=sid)\n    names.append(student.name)", "The loop may issue one query per ID. A bulk query can reduce round trips, but ordering and missing IDs must be handled.", "Compare query counts and confirm ordering and missing-ID behavior.", "diagnostic_reasoning", "recommend_optimization"),
("Unclear naming", "The code uses names that do not explain their purpose.", "def f(x):\n    y = x * 0.18\n    return y", "The names do not explain the calculation; a reviewer should request domain context before renaming.", "Confirm the business meaning and add a calculation test.", "diagnostic_reasoning", "diagnose"),
("Missing edge-case tests", "A function does not define behavior for an empty list.", "def average(values):\n    return sum(values) / len(values)", "The function raises an error for empty input. Tests should define the expected behavior.", "Test empty, one-item, positive, and negative inputs.", "diagnostic_reasoning", "diagnose"),
("Hard-coded configuration", "A connection setting is embedded in application code.", "DATABASE_HOST = 'localhost'\nDATABASE_PORT = 5432", "Environment-specific settings should be configurable, and secrets should not be committed.", "Test separate development and deployment settings without committing credentials.", "diagnostic_reasoning", "diagnose"),
],
"D13_code_improvement": [
("Set membership", "The same collection is checked many times.", "allowed = set(values)\nresults = [item in allowed for item in queries]", "A set can speed repeated membership checks on average, but construction and memory costs should be included.", "Compare results and measure the complete workload including set creation.", "optimization_validation", "recommend_optimization"),
("Deque FIFO", "The code repeatedly removes the first item from a list.", "from collections import deque\nqueue = deque(values)\nwhile queue:\n    item = queue.popleft()", "deque supports efficient removal from the left and suits FIFO queue behavior.", "Compare output order and benchmark both implementations.", "optimization_validation", "recommend_optimization"),
("Parse once", "The same configuration text is parsed repeatedly.", "import json\nconfig = json.loads(config_text)\nresults = [process(config, item) for item in items]", "Parsing once avoids repeated work when configuration is unchanged and safe to reuse.", "Compare outputs and measure parsing and processing separately.", "optimization_validation", "recommend_optimization"),
("Stream a file", "A large file is read fully although each line is processed once.", "def count_chars(path):\n    total = 0\n    with open(path, encoding='utf-8') as f:\n        for line in f:\n            total += len(line)\n    return total", "Line-by-line iteration can reduce peak memory compared with readlines().", "Compare totals and measure peak memory on the same file.", "optimization_validation", "recommend_optimization"),
("Batch ORM access", "Related records are retrieved one at a time.", "students = Student.objects.select_related('department')\nresults = [(s.name, s.department.name) for s in students]", "select_related() can reduce repeated ForeignKey queries when each department is needed.", "Compare query counts and result equality before and after.", "optimization_validation", "recommend_optimization"),
],
"D14_student_friendly_explanations": [
("Time complexity", "A learner asks what O(n) means.", "def display(values):\n    for value in values:\n        print(value)", "O(n) means work grows roughly in proportion to the number of input items. Doubling the input generally doubles the loop iterations.", "Double input size and count loop iterations.", "diagnostic_reasoning", "diagnose"),
("N+1 explanation", "A learner sees many database queries from one page.", "students = Student.objects.all()\nfor s in students:\n    print(s.department.name)", "N+1 means one query gets the main records and additional queries fetch related data for each record. select_related() may help with a ForeignKey.", "Compare query counts before and after and confirm the same data is displayed.", "diagnostic_reasoning", "diagnose"),
("Memory explanation", "A learner asks why a list uses more memory than a generator.", "values = [x * 2 for x in range(1000)]", "A list stores all values in memory. A generator produces values when requested and can reduce memory for one-pass work.", "Compare results and peak memory while consuming both approaches.", "diagnostic_reasoning", "diagnose"),
("Profiling explanation", "A learner asks why profiling should happen before optimization.", "def process(items):\n    return [str(x).lower() for x in items]", "Profiling measures where a program spends time or memory. It helps find the actual bottleneck instead of guessing.", "Profile a representative workload before changing code.", "diagnostic_reasoning", "diagnose"),
("Lazy QuerySet", "A learner asks when a Django QuerySet runs its query.", "students = Student.objects.filter(active=True)\ncount = students.count()", "Creating a QuerySet usually does not fetch all rows immediately. Iteration and methods such as count() cause database work.", "Use query logging to observe which operations execute SQL.", "django_performance", "diagnose"),
],
"D15_project_assessment": [
("Performance test coverage", "A project has no repeatable performance test for its main endpoint.", "def list_students(request):\n    students = Student.objects.all()\n    return JsonResponse({'count': students.count()})", "Assess expected load, define a repeatable test, and record latency and database behavior.", "Run a representative load test and record latency percentiles and query behavior.", "deployment_readiness", "assess_readiness"),
("Database settings", "A project uses development database settings in deployment.", "DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}", "The configuration may not suit production. The right database depends on deployment requirements.", "Review production settings, connection limits, backups, migrations, and secrets.", "deployment_readiness", "assess_readiness"),
("Static files", "A project has not defined how static files will be served.", "STATIC_URL = 'static/'\nSTATIC_ROOT = BASE_DIR / 'staticfiles'", "The project needs a deployment plan for collecting and serving static files; settings alone do not prove server configuration.", "Run collectstatic in a deployment-like environment and verify assets are served.", "deployment_readiness", "assess_readiness"),
("Monitoring", "A project has no visible performance monitoring configuration.", "def process_order(order):\n    return save_order(order)", "Readiness review should check whether errors, latency, resource use, and dependencies can be monitored.", "Verify logs and metrics are emitted and visible in the target environment.", "deployment_readiness", "assess_readiness"),
("Capacity test", "A project has not been tested at its expected request volume.", "def health(request):\n    return JsonResponse({'status': 'ok'})", "A successful health response does not prove the application can handle expected traffic.", "Run a representative load test and record throughput, latency, errors, and resource use.", "deployment_readiness", "assess_readiness"),
],
"D16_structured_report_content": [
("Performance findings", "A report needs to summarize a performance issue.", "finding = {'endpoint': '/students/', 'issue': 'repeated related queries'}", "A useful report separates the issue, supporting evidence, likely cause, recommendation, and validation result.", "Check every claim against evidence and include a measurable success criterion.", "deployment_readiness", "assess_readiness"),
("Optimization comparison", "A report compares original and improved implementations.", "comparison = {'before': 'baseline', 'after': 'optimized'}", "The report should state environment, workload, measurement method, results, correctness checks, and trade-offs.", "Confirm equivalent inputs and retain raw results for both versions.", "deployment_readiness", "assess_readiness"),
("Readiness summary", "A report summarizes unresolved deployment risks.", "checks = {'tests': 'unknown', 'monitoring': 'unknown', 'rollback': 'unknown'}", "Unknown checks should be reported as unknown, not assumed to pass. List the evidence needed for a decision.", "Verify each readiness item against deployment evidence.", "deployment_readiness", "assess_readiness"),
("Evidence table", "A report connects a performance claim to supporting evidence.", "evidence = [{'claim': 'query count changed', 'artifact': 'query-log.csv'}]", "Each claim should identify its supporting artifact and explain what the evidence does and does not prove.", "Open the artifact and confirm it supports the stated claim.", "performance_evidence", "interpret_evidence"),
("Recommendations", "A report needs recommendations with trade-offs.", "recommendation = {'action': 'profile endpoint', 'tradeoff': 'measurement overhead'}", "A recommendation should explain why it is proposed, its assumptions, trade-offs, and how success will be checked.", "Confirm each recommendation has a test and success criterion.", "deployment_readiness", "assess_readiness"),
],
}

def next_id():
    highest = 0
    for path in DATA.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".json", ".jsonl", ".csv"}:
            continue
        try:
            if path.suffix.lower() == ".json":
                obj = json.loads(path.read_text(encoding="utf-8"))
                values = [obj.get("id")] if isinstance(obj, dict) else []
            elif path.suffix.lower() == ".jsonl":
                values = []
                with path.open(encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            obj = json.loads(line)
                            if isinstance(obj, dict):
                                values.append(obj.get("id"))
            else:
                with path.open(encoding="utf-8-sig", newline="") as f:
                    values = [row[0] for row in csv.reader(f) if row]
            for value in values:
                match = re.fullmatch(r"PERF-(\d+)", value or "") if isinstance(value, str) else None
                if match:
                    highest = max(highest, int(match.group(1)))
        except Exception:
            continue
    return highest + 1

def make_record(rid, group, index, template, size):
    title, scenario, code_template, explanation, validation, category, task = template
    code = code_template.replace("{n}", str(size))
    evidence = [{
        "type": "synthetic_code_scenario",
        "description": "Synthetic educational scenario; no real production measurement is supplied.",
        "data": {
            "scenario_type": "synthetic",
            "scenario_group": group,
            "input_size": size,
            "actual_measurement_supplied": False
        },
        "measurement_status": "synthetic",
        "artifact_ref": None
    }]
    context = {
        "track": "D",
        "subcategory": group,
        "scenario_title": title,
        "scenario": scenario,
        "scenario_type": "synthetic",
        "input_size": size,
        "measurement_note": "No real production result or benchmark measurement is claimed."
    }
    if category == "django_performance":
        context.update({"language": "Python", "framework": "Django"})
    elif category == "deployment_readiness":
        context["project_context"] = "Example project assessment scenario"
    else:
        context["language"] = "Python"

    return {
        "id": rid,
        "task": task,
        "category": category,
        "instruction": (
            f"{group}, example {index + 1}: {scenario} "
            "Explain the code or issue, separate supplied facts from assumptions, "
            "and provide suitable analysis or recommendations. Do not invent measurements."
        ),
        "input": {"code": code, "context": context, "evidence": evidence},
        "expected_output": {
            "summary": explanation,
            "findings": [{"issue": f"{title}: {scenario}", "severity": "medium"}],
            "evidence": [{
                "claim": "The supplied code and context describe a synthetic example.",
                "evidence_index": 0,
                "interpretation": "This example supports reasoning about the described pattern, but does not establish a real incident or measured result."
            }],
            "likely_causes": [{
                "cause": explanation,
                "confidence": "medium",
                "rationale": "The explanation follows from the supplied example; real application behavior may differ."
            }],
            "recommendations": [{
                "action": explanation,
                "rationale": "Use the recommendation only when it matches actual requirements and measured behavior.",
                "assumptions": [
                    "The example represents the behavior being discussed.",
                    "Correctness and required application behavior must be preserved."
                ]
            }],
            "tradeoffs": [{
                "recommendation": explanation,
                "tradeoff": "The change may affect readability, memory, execution time, query behavior, or operational complexity."
            }],
            "validation_steps": [
                {
                    "test": validation,
                    "success_criterion": "Required behavior is preserved and the relevant result is checked."
                },
                {
                    "test": "Repeat the check with representative inputs and retain the test output.",
                    "success_criterion": "The result is reproducible and performance claims are supported by recorded evidence."
                }
            ],
            "uncertainty": [
                "Synthetic educational scenario, not a verified production incident.",
                "No real performance measurement is supplied.",
                "The correct solution depends on application requirements and context."
            ],
            "readiness": {
                "status": "not_assessed",
                "reasons": [
                    "Candidate record generated from a synthetic scenario.",
                    "Technical and human review are pending."
                ]
            }
        }
    }

def main():
    if not SCHEMA.exists():
        raise FileNotFoundError(f"Schema not found: {SCHEMA}")
    if JSONL.exists() or MANIFEST.exists() or REPORT.exists():
        raise FileExistsError(f"Track D output already exists: {OUT}. Existing files were not overwritten.")

    missing = set(TARGETS) - set(BANKS)
    if missing:
        raise ValueError(f"Missing template banks: {sorted(missing)}")

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    OUT.mkdir(parents=True, exist_ok=True)

    serial = next_id()
    records, manifest, counts = [], [], {}

    for group, target in TARGETS.items():
        bank = BANKS[group]
        counts[group] = 0
        for index in range(target):
            template = bank[index % len(bank)]
            size = SIZES[(index // len(bank)) % len(SIZES)]
            rid = f"PERF-{serial:04d}"
            serial += 1
            record = make_record(rid, group, index, template, size)
            errors = list(validator.iter_errors(record))
            if errors:
                details = "; ".join(
                    f"{list(error.absolute_path)}: {error.message}" for error in errors
                )
                raise ValueError(f"{rid} schema errors: {details}")
            records.append(record)
            manifest.append([
                rid, record["category"], record["task"], "synthetic",
                group, "pending_technical_review"
            ])
            counts[group] += 1

    with JSONL.open("w", encoding="utf-8", newline="\n") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    with MANIFEST.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "id", "category", "task", "evidence_status",
            "track_d_subcategory", "review_status"
        ])
        writer.writerows(manifest)

    report = {
        "track": "D",
        "target": sum(TARGETS.values()),
        "total_generated": len(records),
        "schema_valid": len(records),
        "schema_invalid": 0,
        "evidence_status": "synthetic",
        "training_approval": "pending_technical_and_human_review",
        "subcategory_counts": counts,
        "note": "Synthetic candidate records, not claimed as real-world incidents or measured benchmarks. Existing master data and Track C outputs were not modified."
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n======================================")
    print("TRACK D BULK GENERATION COMPLETE")
    print("======================================")
    print("Generated:", len(records))
    print("Schema valid:", len(records))
    print("Schema invalid: 0")
    for group, count in counts.items():
        print(f"{group}: {count}")
    print("\nAll generated records are labelled synthetic.")
    print("Existing master data and Track C outputs were not modified.")
    print("\nOutput files:")
    print(JSONL.relative_to(ROOT))
    print(MANIFEST.relative_to(ROOT))
    print(REPORT.relative_to(ROOT))
    print("\nTraining approval: PENDING")
    print("======================================")

if __name__ == "__main__":
    main()
