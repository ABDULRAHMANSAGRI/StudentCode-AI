
import csv
import json
import statistics
import sys
from pathlib import Path
from time import perf_counter

import django
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUTPUT_DIR = ROOT / "data" / "benchmarks"
ORM_DIR = OUTPUT_DIR / "orm"
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"

RECORD_ID = "PERF-0108"
RECORD_PATH = OUTPUT_DIR / f"{RECORD_ID}.json"
RAW_PATH = OUTPUT_DIR / f"{RECORD_ID}_raw.csv"
DB_PATH = ORM_DIR / "prefetch_benchmark.sqlite3"

STUDENT_COUNT = 200
COURSE_COUNT = 20
REPETITIONS = 5


def configure_django():
    settings.configure(
        SECRET_KEY="prefetch-benchmark-only",
        INSTALLED_APPS=[
            "django.contrib.contenttypes",
            "src.orm_benchmark",
        ],
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": DB_PATH,
            }
        },
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        USE_TZ=True,
        DEBUG=True,
    )

    django.setup()

    global Student, Course, Department
    from src.orm_benchmark.models import Course, Department, Student


def create_tables_and_data():
    with connection.schema_editor() as editor:
        existing = connection.introspection.table_names()

        if Department._meta.db_table not in existing:
            editor.create_model(Department)

        existing = connection.introspection.table_names()

        if Student._meta.db_table not in existing:
            editor.create_model(Student)

        existing = connection.introspection.table_names()

        if Course._meta.db_table not in existing:
            editor.create_model(Course)

    if Student.objects.exists() or Course.objects.exists():
        raise RuntimeError(
            "Benchmark database already contains data. "
            "Inspect it before rerunning."
        )

    departments = [
        Department.objects.create(name=f"Department {i}")
        for i in range(4)
    ]

    students = [
        Student.objects.create(
            name=f"Student {i:04d}",
            department=departments[i % 4],
        )
        for i in range(STUDENT_COUNT)
    ]

    courses = [
        Course.objects.create(name=f"Course {i:02d}")
        for i in range(COURSE_COUNT)
    ]

    # Each student is enrolled in three courses.
    for student in students:
        first = int(student.id) % COURSE_COUNT
        selected_courses = [
            courses[first],
            courses[(first + 1) % COURSE_COUNT],
            courses[(first + 2) % COURSE_COUNT],
        ]
        student.courses.add(*selected_courses)


def run_without_prefetch():
    students = Student.objects.all().order_by("id")

    return [
        (
            student.name,
            tuple(
                student.courses.order_by("id").values_list(
                    "name", flat=True
                )
            ),
        )
        for student in students
    ]


def run_with_prefetch():
    from django.db.models import Prefetch

    students = (
        Student.objects
        .prefetch_related(
            Prefetch(
                "courses",
                queryset=Course.objects.order_by("id"),
            )
        )
        .order_by("id")
    )

    return [
        (
            student.name,
            tuple(course.name for course in student.courses.all()),
        )
        for student in students
    ]


def measure(function, approach):
    rows = []

    for repetition in range(1, REPETITIONS + 1):
        start = perf_counter()

        with CaptureQueriesContext(connection) as captured:
            result = function()

        elapsed = perf_counter() - start
        query_count = len(captured)

        assert len(result) == STUDENT_COUNT

        rows.append({
            "approach": approach,
            "repetition": repetition,
            "query_count": query_count,
            "wall_seconds": elapsed,
            "returned_students": len(result),
            "returned_course_links": sum(
                len(courses) for _, courses in result
            ),
        })

        print(
            f"{approach}: repetition {repetition}/{REPETITIONS}, "
            f"queries={query_count}, time={elapsed:.6f}s"
        )

    return rows


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ORM_DIR.mkdir(parents=True, exist_ok=True)

    for path in (RECORD_PATH, RAW_PATH, DB_PATH):
        if path.exists():
            raise FileExistsError(
                f"{path} already exists. Inspect it before rerunning."
            )

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(SCHEMA_PATH)

    configure_django()
    create_tables_and_data()

    baseline = run_without_prefetch()
    optimized = run_with_prefetch()

    assert baseline == optimized, (
        "Results differ between ORM approaches."
    )

    assert len(baseline) == STUDENT_COUNT
    assert sum(len(courses) for _, courses in baseline) == (
        STUDENT_COUNT * 3
    )

    print("\nCorrectness check: PASS")
    print(f"Students: {len(baseline)}")
    print(
        "Student-course links:",
        sum(len(courses) for _, courses in baseline),
    )

    raw_rows = []
    raw_rows.extend(
        measure(run_without_prefetch, "without_prefetch")
    )
    raw_rows.extend(
        measure(run_with_prefetch, "with_prefetch")
    )

    with RAW_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(raw_rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(raw_rows)

    summary = {}

    for approach in ("without_prefetch", "with_prefetch"):
        selected = [
            row for row in raw_rows
            if row["approach"] == approach
        ]

        summary[approach] = {
            "median_query_count": statistics.median(
                row["query_count"] for row in selected
            ),
            "median_wall_seconds": statistics.median(
                row["wall_seconds"] for row in selected
            ),
        }

    record = {
        "id": RECORD_ID,
        "task": "interpret_evidence",
        "category": "django_performance",
        "instruction": (
            "Interpret measured Django ORM evidence comparing "
            "ManyToMany relationship access with and without "
            "prefetch_related(). Verify result equivalence and "
            "distinguish query counts from wall-clock timings."
        ),
        "input": {
            "code": (
                "students = Student.objects.all().order_by('id')\n"
                "for student in students:\n"
                "    courses = student.courses.all()\n\n"
                "students = Student.objects.prefetch_related('courses')"
            ),
            "context": {
                "environment": "Windows 11, Python 3.14.6, Django 5.2.18",
                "database": "SQLite",
                "student_count": STUDENT_COUNT,
                "course_count": COURSE_COUNT,
                "courses_per_student": 3,
                "repetitions_per_approach": REPETITIONS,
                "relationship": "Student-Course ManyToMany",
                "measurement_method": (
                    "CaptureQueriesContext and perf_counter"
                ),
                "database_file": (
                    "data/benchmarks/orm/prefetch_benchmark.sqlite3"
                ),
            },
            "evidence": [
                {
                    "type": "orm_query_profile",
                    "description": (
                        "Median query counts and wall-clock timings "
                        "from five repetitions per approach."
                    ),
                    "data": summary,
                    "measurement_status": "measured",
                    "artifact_ref": (
                        "data/benchmarks/PERF-0108_raw.csv"
                    ),
                },
                {
                    "type": "correctness_check",
                    "description": (
                        "Both approaches returned identical ordered "
                        "student and course values."
                    ),
                    "data": {
                        "passed": True,
                        "returned_students": STUDENT_COUNT,
                        "returned_course_links": STUDENT_COUNT * 3,
                    },
                    "measurement_status": "documented",
                    "artifact_ref": (
                        "scripts/benchmark_django_prefetch.py"
                    ),
                },
            ],
        },
        "expected_output": {
            "summary": (
                "Compare ManyToMany query counts and timings "
                "with and without prefetch_related()."
            ),
            "findings": [],
            "evidence": [],
            "likely_causes": [],
            "recommendations": [],
            "tradeoffs": [],
            "validation_steps": [
                {
                    "test": "Compare returned student and course values.",
                    "success_criterion": (
                        "Both approaches return identical ordered values."
                    ),
                },
                {
                    "test": "Repeat query-count measurements.",
                    "success_criterion": (
                        "Five measurements exist for each approach."
                    ),
                },
                {
                    "test": "Inspect captured SQL query counts.",
                    "success_criterion": (
                        "Both approaches have recorded query counts."
                    ),
                },
            ],
            "uncertainty": [
                "SQLite timings may not represent production databases.",
                "The benchmark uses a synthetic dataset.",
                "Local caching and hardware can affect wall-clock timings.",
            ],
            "readiness": {
                "status": "not_assessed",
                "reasons": [
                    "This is an ORM profiling experiment, "
                    "not a deployment readiness assessment."
                ],
            },
        },
    }

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(record),
        key=lambda error: list(error.absolute_path),
    )

    if errors:
        for error in errors:
            print(
                "Schema error:",
                list(error.absolute_path),
                error.message,
            )
        raise ValueError("PERF-0108 schema validation failed.")

    RECORD_PATH.write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )

    print("\nSchema validation: PASS (PERF-0108)")
    print(f"Record: {RECORD_PATH.relative_to(ROOT)}")
    print(f"Raw CSV: {RAW_PATH.relative_to(ROOT)}")
    print(f"Database: {DB_PATH.relative_to(ROOT)}")

    print("\nMedian comparison:")
    for approach, values in summary.items():
        print(
            f"{approach}: "
            f"queries={values['median_query_count']}, "
            f"time={values['median_wall_seconds']:.6f}s"
        )

    print(
        "\nBenchmark complete. "
        "Candidate JSONL and manifest have NOT been modified."
    )


if __name__ == "__main__":
    main()
