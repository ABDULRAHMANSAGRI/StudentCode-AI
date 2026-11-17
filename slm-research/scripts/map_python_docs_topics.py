#!/usr/bin/env python3
"""Create a local topic map for the collected Python 3.14 documentation."""
from pathlib import Path
import csv
import re
from collections import Counter

PROJECT = Path(r"D:\private_performance_slm")
ROOT = PROJECT / "data" / "source_docs" / "python314" / "inventory"
INVENTORY = ROOT / "python_docs_inventory.csv"
OUT_CSV = ROOT / "python_docs_topic_map.csv"
OUT_REPORT = ROOT / "topic_map_report.txt"

# Categories are for prioritization, not assertions that a page is suitable
# for training. A page may match multiple categories.
RULES = {
    "profiling_and_benchmarking": [
        "profile", "profiling", "cprofile", "profile.Profile", "timeit",
        "perf_counter", "benchmark", "performance measurement"
    ],
    "memory_and_allocation": [
        "tracemalloc", "memory", "allocation", "garbage collection",
        "gc module", "weakref"
    ],
    "data_structures_and_algorithms": [
        "time complexity", "complexity", "collections", "deque", "counter",
        "heapq", "bisect", "array", "list", "dict", "set"
    ],
    "concurrency_and_parallelism": [
        "threading", "multiprocessing", "concurrent.futures", "asyncio",
        "subprocess", "gil", "free-threaded", "parallel"
    ],
    "runtime_and_interpreter": [
        "interpreter", "bytecode", "execution model", "sys module",
        "import system", "optimization", "compile", "python command"
    ],
    "packaging_and_deployment": [
        "venv", "virtual environment", "pip", "installing python modules",
        "packaging", "distributing", "deployment", "site-packages",
        "command line"
    ],
    "c_api_and_extensions": [
        "c api", "extension module", "embedding", "extending and embedding",
        "reference counting", "pyobject", "limited api", "stable abi"
    ],
    "errors_testing_and_diagnostics": [
        "unittest", "doctest", "warnings", "logging", "faulthandler",
        "debugging", "traceback", "assert", "test"
    ],
    "networking_and_io": [
        "socket", "http", "urllib", "async", "io module", "file i/o",
        "selectors", "ssl", "json", "pickle"
    ],
    "security_and_reliability": [
        "security", "hash collision", "hash randomization", "audit hook",
        "subprocess", "pickle", "temporary file", "secrets"
    ],
}

def normalize(s):
    return re.sub(r"\s+", " ", (s or "")).lower()

def main():
    if not INVENTORY.exists():
        raise SystemExit(f"Inventory CSV not found: {INVENTORY}")

    with INVENTORY.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit("Inventory CSV has no records.")

    counts = Counter()
    for row in rows:
        title = row.get("title", "")
        rel = row.get("relative_path", "")
        text_rel = row.get("extracted_text_path", "")
        text_path = PROJECT / text_rel if text_rel else None
        # Read only a bounded amount for classification; full text remains unchanged.
        body = ""
        if text_path and text_path.exists():
            try:
                with text_path.open("r", encoding="utf-8", errors="replace") as tf:
                    body = tf.read(120_000)
            except OSError:
                body = ""
        haystack = normalize(" ".join([title, rel.replace("/", " "), body]))
        matched = []
        for category, keywords in RULES.items():
            hits = [kw for kw in keywords if normalize(kw) in haystack]
            if hits:
                matched.append(category)
                counts[category] += 1
        # Deterministic ranking: more relevant-topic matches first, then title/path.
        row["topic_categories"] = ";".join(matched) if matched else "unclassified"
        row["topic_match_count"] = str(len(matched))
        row["priority_band"] = (
            "A-review-first" if len(matched) >= 3 else
            "B-review-next" if len(matched) >= 1 else
            "C-general-reference"
        )

    rows.sort(key=lambda r: (
        {"A-review-first": 0, "B-review-next": 1, "C-general-reference": 2}
        .get(r["priority_band"], 3),
        -int(r["topic_match_count"]),
        (r.get("title") or "").lower(),
        r.get("relative_path", "").lower(),
    ))

    fields = list(rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    band_counts = Counter(r["priority_band"] for r in rows)
    unclassified = sum(r["topic_categories"] == "unclassified" for r in rows)
    lines = [
        "PYTHON DOCUMENTATION TOPIC MAP",
        f"Inventory pages: {len(rows)}",
        f"Priority A (3+ topic matches): {band_counts['A-review-first']}",
        f"Priority B (1-2 topic matches): {band_counts['B-review-next']}",
        f"Priority C (no keyword matches): {band_counts['C-general-reference']}",
        f"Unclassified pages: {unclassified}",
        "",
        "Pages matching each topic (overlap is expected):",
    ]
    lines.extend(f"  {k}: {counts[k]}" for k in RULES)
    lines.extend([
        "",
        "IMPORTANT: These are keyword-based prioritization signals, not a quality",
        "assessment, source approval, license decision, or training approval.",
        f"Topic map CSV: {OUT_CSV}",
    ])
    OUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
