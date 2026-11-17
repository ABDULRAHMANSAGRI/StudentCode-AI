
import csv
import json
import os
import statistics
import sys
from pathlib import Path
from time import perf_counter

import django
from django.conf import settings
from django.db import connection, reset_queries
from django.test.utils import CaptureQueriesContext
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUTPUT_DIR = ROOT / "data" / "benchmarks"
ORM_OUTPUT_DIR = OUTPUT_DIR / "orm"
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"
CANDIDATE_PATH = ROOT / "data" / "raw" / "performance_dataset_candidates.jsonl"
MANIFEST_PATH = ROOT / "data" / "raw" / "dataset_manifest.csv"

RECORD_ID = "PERF-0106"
RECORD_PATH = OUTPUT_DIR / f"{RECORD_ID}.json"
RAW_PATH = OUTPUT_DIR / f"{RECORD_ID}_raw.csv"
DB_PATH = ORM_OUTPUT_DIR / "benchmark.sqlite3"

STUDENT_COUNT = 200
REPETITIONS = 5


def configure_django():
    if not settings.configured:
        settings.configure(
            SECRET_KEY="local-orm-benchmark-only",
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

    # Import models after Django setup.
    global Student, Department
    from src.orm_benchmark.models import Department, Student


def create_tables_and_data():
    with connection.schema_editor() as editor:
        existing_tables = connection.introspection.table_names()

        if Department._meta.db_table not in existing_tables:
            editor.create_model(Department)

        existing_tables = connection.introspection.table_names()

        if Student._meta.db_table not in existing_tables:
            editor.create_model(Student)

    if Student.objects.exists():
        if Student.objects.count() != STUDENT_COUNT:
            raise ValueError(
                "Existing benchmark database has a different student count. "
                "Inspect the database before proceeding."
            )
        return

    departments = [
        Department(name="Computer Science"),
        Department(name="Artificial Intelligence"),
        Department(name="Information Technology"),
        Department(name="Electronics"),
    ]

    Department.objects.bulk_create(departments)
    departments = list(Department.objects.all())

    students = [
        Student(
            name=f"Student {i:04d}",
            department=departments[i % len(departments)],
        )
        for i in range(STUDENT_COUNT)
    ]

    Student.objects.bulk_create(students)


def run_without_select_related():
    students = Student.objects.all().order_by("id")

    return [
        (student.name, student.department.name)
        for student in students
    ]


def run_with_select_related():
    students = (
        Student.objects
        .select_related("department")
        .order_by("id")
    )

    return [
        (student.name, student.department.name)
        for student in students
    ]


def measure_approach(function, approach):
    rows = []

    for repetition in range(1, REPETITIONS + 1):
        reset_queries()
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
            "returned_rows": len(result),
        })

        print(
            f"{approach}: repetition {repetition}/{REPETITIONS}, "
            f"queries={query_count}, time={elapsed:.6f}s"
        )

    return rows


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ORM_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for path in (RECORD_PATH, RAW_PATH):
        if path.exists():
            raise FileExistsError(
                f"{path.name} already exists. Inspect it before rerunning."
            )

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(SCHEMA_PATH)

    if not CANDIDATE_PATH.exists() or not MANIFEST_PATH.exists():
        raise FileNotFoundError(
            "Candidate JSONL or dataset manifest is missing."
        )

    if RECORD_ID in CANDIDATE_PATH.read_text(encoding="utf-8"):
        raise ValueError(f"{RECORD_ID} already exists in candidate JSONL.")

    with MANIFEST_PATH.open("r", newline="", encoding="utf-8") as file:
        manifest_rows = list(csv.reader(file))

    if any(row and row[0] == RECORD_ID for row in manifest_rows):
        raise ValueError(f"{RECORD_ID} already exists in manifest.")

    configure_django()
    create_tables_and_data()

    if Student.objects.count() != STUDENT_COUNT:
        raise AssertionError("Unexpected database student count.")

    baseline_result = run_without_select_related()
    optimized_result = run_with_select_related()

    assert baseline_result == optimized_result, (
        "The two ORM approaches returned different results."
    )

    print("\nCorrectness check: PASS")
    print(f"Student records: {len(baseline_result)}")

    raw_rows = []
    raw_rows.extend(
        measure_approach(
            run_without_select_related,
            "without_select_related",
        )
    )
    raw_rows.extend(
        measure_approach(
            run_with_select_related,
            "with_select_related",
        )
    )

    with RAW_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=raw_rows[0].keys())
        writer.writeheader()
        writer.writerows(raw_rows)

    summary = {}

    for approach in (
        "without_select_related",
        "with_select_related",
    ):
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
            "Interpret measured Django ORM evidence comparing related-object "
            "access with and without select_related(). Distinguish query "
            "count from execution time and verify result equivalence."
        ),
        "input": {
            "code": (
                "students = Student.objects.all().order_by('id')\n"
                "for student in students:\n"
                "    print(student.department.name)\n\n"
                "students = Student.objects.select_related('department').order_by('id')"
            ),
            "context": {
                "environment": "Windows 11, Python 3.14.6, Django 5.2.18",
                "database": "SQLite",
                "student_count": STUDENT_COUNT,
                "repetitions_per_approach": REPETITIONS,
                "relationship": "Student.department ForeignKey Department",
                "measurement_method": "CaptureQueriesContext and perf_counter",
                "database_file": "data/benchmarks/orm/benchmark.sqlite3",
            },
            "evidence": [
                {
                    "type": "orm_query_profile",
                    "description": (
                        "Median SQL query counts and wall-clock times "
                        "for both ORM approaches."
                    ),
                    "data": summary,
                    "measurement_status": "measured",
                    "artifact_ref": "data/benchmarks/PERF-0106_raw.csv",
                },
                {
                    "type": "correctness_check",
                    "description": (
                        "Both approaches returned identical ordered "
                        "student and department values."
                    ),
                    "data": {
                        "passed": True,
                        "returned_rows": STUDENT_COUNT,
                    },
                    "measurement_status": "documented",
                    "artifact_ref": "scripts/benchmark_django_orm.py",
                },
            ],
        },
        "expected_output": {
            "summary": (
                "Compare ORM query counts and timings for related-object "
                "access with and without select_related()."
            ),
            "findings": [],
            "evidence": [],
            "likely_causes": [],
            "recommendations": [],
            "tradeoffs": [],
            "validation_steps": [
                {
                    "test": "Verify both ORM approaches return identical results.",
                    "success_criterion": "Both result collections contain identical ordered values.",
                },
                {
                    "test": "Repeat query-count and timing measurements.",
                    "success_criterion": "Five measurements are recorded for each approach.",
                },
                {
                    "test": "Inspect SQL query counts.",
                    "success_criterion": "Query counts are captured separately for both approaches.",
                },
            ],
            "uncertainty": [
                "SQLite timings may not represent production database performance.",
                "Small local datasets and caching can affect timing.",
                "The experiment uses a synthetic dataset rather than a real application workload.",
            ],
            "readiness": {
                "status": "not_assessed",
                "reasons": [
                    "ORM profiling experiment only; no deployment readiness assessment."
                ],
            },
        },
    }

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(record)

    print("\nSchema validation: PASS (PERF-0106)")

    RECORD_PATH.write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )

    with CANDIDATE_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")

    with MANIFEST_PATH.open(
        "a", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            RECORD_ID,
            "django_performance",
            "measured",
            "django_orm_select_related",
            "pending_review",
        ])

    print("\nPERF-0106 completed successfully.")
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


if __name__ == "__main__":
    main()
