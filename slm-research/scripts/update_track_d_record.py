
import json
from pathlib import Path
from jsonschema import Draft202012Validator

record_path = Path("data/staging/track_d_first_task.json")
schema_path = Path("configs/dataset_schema.json")

record = json.loads(record_path.read_text(encoding="utf-8"))
schema = json.loads(schema_path.read_text(encoding="utf-8"))

record["input"]["evidence"] = [
    {
        "type": "automated_test",
        "description": (
            "Three pytest tests passed on Windows using Python 3.14.6."
        ),
        "data": {
            "test_file": "tests/test_track_d_mutable_default.py",
            "tests_collected": 3,
            "tests_passed": 3,
            "tests_failed": 0,
            "verification": (
                "Original bug reproduced; corrected implementation "
                "and supplied-list behavior verified."
            )
        },
        "measurement_status": "documented",
        "artifact_ref": "tests/test_track_d_mutable_default.py"
    }
]

errors = list(Draft202012Validator(schema).iter_errors(record))

if errors:
    for error in errors:
        print("SCHEMA ERROR:", error.message)
    raise SystemExit("Record not updated.")

record_path.write_text(
    json.dumps(record, indent=2),
    encoding="utf-8"
)

print("PERF-0103 updated successfully.")
print("Schema validation: PASS")
