#!/usr/bin/env python3
"""
Local bulk candidate generator for the Python documentation corpus.

Reads the existing topic map, extracted docs, and project schema. Uses only the
local Ollama endpoint; it does not call external APIs. Writes to a new staging
folder and never modifies the main dataset or manifest.

Run from PowerShell:
  python .\scripts\generate_python_docs_bulk.py --check
  python .\scripts\generate_python_docs_bulk.py --max-pages 50
  python .\scripts\generate_python_docs_bulk.py --all

Requires:
  - Ollama running locally with the configured model pulled
  - jsonschema installed in the Python environment used to run this script
"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT = Path(r"D:\private_performance_slm")
SCHEMA_PATH = PROJECT / "configs" / "dataset_schema.json"
TOPIC_MAP_PATH = PROJECT / "data" / "source_docs" / "python314" / "inventory" / "python_docs_topic_map.csv"
STAGING_ROOT = PROJECT / "data" / "staging" / "python_docs_bulk_001"
CANDIDATES_PATH = STAGING_ROOT / "candidates.jsonl"
REPORT_PATH = STAGING_ROOT / "generation_report.json"
ERRORS_PATH = STAGING_ROOT / "generation_errors.jsonl"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/chat")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:1.5b")
BATCH_SIZE = 25
SOURCE_CHARS = 9000
MAX_RETRIES = 2

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def norm(s: str) -> str:
    return re.sub(r"\W+", " ", (s or "").lower()).strip()

def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", errors="replace")).hexdigest()

def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except json.JSONDecodeError:
                print(f"Warning: ignored invalid JSON in {path}:{line_no}", file=sys.stderr)
    return rows

def iter_jsonl_files(root: Path):
    if not root.exists():
        return
    for p in root.rglob("*.jsonl"):
        # Avoid counting current output twice.
        if p.resolve() == CANDIDATES_PATH.resolve():
            continue
        yield p

def collect_existing_ids() -> set[str]:
    ids: set[str] = set()
    main_path = PROJECT / "data" / "raw" / "performance_dataset_candidates.jsonl"
    for path in [main_path]:
        for row in load_jsonl(path):
            if row.get("id"):
                ids.add(str(row["id"]))
    staging = PROJECT / "data" / "staging"
    for p in iter_jsonl_files(staging):
        for row in load_jsonl(p):
            if row.get("id"):
                ids.add(str(row["id"]))
    return ids

def next_id_factory(existing: set[str]):
    # Existing project IDs use PERF-####. Start after the highest numbered PERF ID.
    numbers = []
    for value in existing:
        m = re.fullmatch(r"PERF-(\d+)", value)
        if m:
            numbers.append(int(m.group(1)))
    n = max(numbers, default=100) + 1
    def next_id():
        nonlocal n
        while f"PERF-{n:04d}" in existing:
            n += 1
        result = f"PERF-{n:04d}"
        existing.add(result)
        n += 1
        return result
    return next_id

def get_local_ollama_tags():
    tags_url = OLLAMA_URL.rsplit("/api/chat", 1)[0] + "/api/tags"
    req = urllib.request.Request(tags_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))

def call_ollama(prompt: str, schema: dict[str, Any]) -> str:
    payload = {
        "model": MODEL,
        "stream": False,
        "format": schema,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You create cautious, source-grounded training-data candidates for a software "
                    "performance profiling and deployment-readiness assistant. Use only facts in "
                    "the supplied documentation excerpt. Do not invent measured results, benchmark "
                    "numbers, incidents, citations, or guarantees. Distinguish documented facts from "
                    "measurements. If evidence is insufficient, explicitly state uncertainty. Output "
                    "one JSON object matching the supplied schema and nothing else."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "options": {"temperature": 0.1, "num_ctx": 8192},
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body.get("message", {}).get("content", "")

def extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    # Defensive fallback if the model adds surrounding prose despite JSON mode.
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        obj = json.loads(text[start:end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("Model response did not contain a JSON object.")

def make_prompt(row: dict[str, str], source_text: str, candidate_id: str, schema: dict[str, Any]) -> str:
    excerpt = source_text[:SOURCE_CHARS]
    return f"""
Create exactly ONE high-quality dataset candidate for a software performance profiling and deployment-readiness assessment platform.

Constraints:
- Candidate ID must be exactly {candidate_id}.
- Use the supplied source excerpt as the only factual basis for documentation claims.
- This is documentation evidence, not a runtime measurement. Do not claim an actual measured speedup, memory reduction, production incident, or benchmark result.
- Create a realistic diagnostic or engineering decision scenario related to the excerpt. Do not merely ask for a definition.
- Make the code example small and valid when code is useful; otherwise use an empty string if allowed by the schema.
- Include actionable validation steps and meaningful tradeoffs.
- Clearly state what is documented, what is inferred, what is unknown, and what would need measurement.
- Source URL must be {row.get('canonical_url', '')}
- Source page title: {row.get('title', '')}
- Relative source path: {row.get('relative_path', '')}
- Topic hints (heuristic only): {row.get('topic_categories', 'unclassified')}
- The evidence artifact reference must preserve the source URL above.
- Avoid generic advice unsupported by the excerpt. If this page does not support a useful, distinct scenario, return a candidate that explicitly identifies the evidence limitation rather than fabricating a claim.
- Return a single JSON object that satisfies the schema. Do not include markdown fences.

SCHEMA:
{json.dumps(schema, ensure_ascii=False)}

SOURCE EXCERPT:
<<<
{excerpt}
>>>
""".strip()

def candidate_fingerprint(row: dict[str, Any]) -> str:
    # Similarity guard is intentionally conservative: only compare key prompt-like fields.
    parts = [
        str(row.get("task", "")),
        str(row.get("category", "")),
        str(row.get("instruction", "")),
        str(row.get("input", {}).get("context", "") if isinstance(row.get("input"), dict) else ""),
        str(row.get("input", {}).get("code", "") if isinstance(row.get("input"), dict) else ""),
    ]
    return sha(norm(" ".join(parts)))

def is_near_duplicate(row: dict[str, Any], fingerprints: list[str]) -> bool:
    # Exact duplicate first; then use text similarity on instruction + task.
    fp = candidate_fingerprint(row)
    if fp in fingerprints:
        return True
    probe = norm(str(row.get("task", "")) + " " + str(row.get("instruction", "")))
    for old in fingerprints[-3000:]:
        # Fingerprints are hashes, so similarity is computed against prior text separately
        # in main; this function is retained for exact duplicate detection only.
        if old == fp:
            return True
    return False

def read_text_for_row(row: dict[str, str]) -> str:
    rel = row.get("extracted_text_path", "").strip()
    if not rel:
        raise FileNotFoundError("Inventory row has no extracted_text_path")
    p = PROJECT / rel
    if not p.is_file():
        raise FileNotFoundError(f"Extracted text missing: {p}")
    return p.read_text(encoding="utf-8", errors="replace")

def main():
    global MODEL
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="check prerequisites and exit without generating")
    group.add_argument("--max-pages", type=int, default=0, help="process up to this many not-yet-processed pages; 0 means all")
    group.add_argument("--all", action="store_true", help="process all not-yet-processed pages (same as default)")
    parser.add_argument("--priority", choices=["A", "AB", "ALL"], default="AB",
                        help="A = priority A only; AB = A and B; ALL = every page")
    parser.add_argument("--records-per-page", type=int, default=1,
                        help="candidate drafts per source page (default 1; avoid inflating counts)")
    parser.add_argument("--model", default=MODEL, help="local Ollama model name")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE,
                        help="print progress every N pages")
    args = parser.parse_args()

    MODEL = args.model
    STAGING_ROOT.mkdir(parents=True, exist_ok=True)

    if not SCHEMA_PATH.is_file():
        raise SystemExit(f"Schema not found: {SCHEMA_PATH}")
    if not TOPIC_MAP_PATH.is_file():
        raise SystemExit(f"Topic map not found: {TOPIC_MAP_PATH}")

    try:
        import jsonschema
    except ImportError:
        raise SystemExit("Missing jsonschema package. Install with: python -m pip install jsonschema")

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8-sig"))
    with TOPIC_MAP_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        source_rows = list(csv.DictReader(f))

    # Confirm the local model is available before starting.
    try:
        tags = get_local_ollama_tags()
        model_names = [m.get("name", "") for m in tags.get("models", [])]
    except Exception as e:
        raise SystemExit(
            f"Cannot reach local Ollama at {OLLAMA_URL}: {e}\n"
            "Start Ollama and verify it with: ollama list"
        )
    if not any(name == MODEL or name.startswith(MODEL + ":") for name in model_names):
        raise SystemExit(
            f"Model '{MODEL}' is not listed by local Ollama.\n"
            f"Available models: {', '.join(model_names) or '(none)'}\n"
            f"Pull it locally first if appropriate: ollama pull {MODEL}"
        )

    try:
        validator = jsonschema.Draft202012Validator(schema)
    except Exception:
        validator = jsonschema.validators.validator_for(schema)(schema)
    schema_errors = list(validator.iter_errors({}))
    # Empty object is expected to fail required fields; this check merely ensures
    # validator construction succeeded, so discard expected validation errors.
    _ = schema_errors

    existing_output = load_jsonl(CANDIDATES_PATH)
    existing_ids = collect_existing_ids()
    existing_ids.update(str(x.get("id")) for x in existing_output if x.get("id"))
    next_id = next_id_factory(existing_ids)
    seen_ids = {str(x.get("id")) for x in existing_output if x.get("id")}
    seen_fingerprints = [candidate_fingerprint(x) for x in existing_output]
    seen_texts = [
        norm(str(x.get("task", "")) + " " + str(x.get("instruction", "")))
        for x in existing_output
    ]
    processed_urls = {
        str(x.get("input", {}).get("evidence", {}).get("artifact_ref", ""))
        for x in existing_output if isinstance(x.get("input"), dict)
    }
    processed_urls.discard("")

    eligible = []
    for row in source_rows:
        band = row.get("priority_band", "C-general-reference")
        if args.priority == "A" and band != "A-review-first":
            continue
        if args.priority == "AB" and band not in ("A-review-first", "B-review-next"):
            continue
        if args.priority == "ALL" or band in ("A-review-first", "B-review-next", "C-general-reference"):
            if row.get("canonical_url", "").strip() not in processed_urls:
                eligible.append(row)

    if args.max_pages > 0:
        eligible = eligible[:args.max_pages]

    if args.check:
        print("PREREQUISITE CHECK: PASS")
        print(f"Schema: {SCHEMA_PATH}")
        print(f"Topic map rows: {len(source_rows)}")
        print(f"Eligible unprocessed pages (priority {args.priority}): {len(eligible)}")
        print(f"Local Ollama model: {MODEL}")
        print(f"Existing staged candidates: {len(existing_output)}")
        print(f"Output: {CANDIDATES_PATH}")
        print("No generation performed.")
        return

    report = {
        "started_at_utc": utc_now(),
        "model": MODEL,
        "ollama_url": OLLAMA_URL,
        "priority": args.priority,
        "records_per_page": args.records_per_page,
        "eligible_pages": len(eligible),
        "generated": 0,
        "schema_valid": 0,
        "schema_invalid": 0,
        "exact_or_near_duplicates": 0,
        "generation_errors": 0,
        "not_training_approved": True,
        "main_dataset_modified": False,
        "main_manifest_modified": False,
    }
    errors_out = ERRORS_PATH.open("a", encoding="utf-8")
    output = CANDIDATES_PATH.open("a", encoding="utf-8")
    try:
        for page_idx, row in enumerate(eligible, 1):
            url = row.get("canonical_url", "").strip()
            try:
                source_text = read_text_for_row(row)
                if len(source_text.strip()) < 300:
                    raise ValueError("Source text too short to ground a useful candidate.")
            except Exception as e:
                report["generation_errors"] += 1
                errors_out.write(json.dumps({
                    "time_utc": utc_now(), "source_url": url,
                    "relative_path": row.get("relative_path", ""), "stage": "read_source",
                    "error": repr(e)
                }, ensure_ascii=False) + "\n")
                continue

            for _ in range(max(1, args.records_per_page)):
                candidate_id = next_id()
                prompt = make_prompt(row, source_text, candidate_id, schema)
                last_error = None
                for attempt in range(MAX_RETRIES + 1):
                    try:
                        raw = call_ollama(prompt, schema)
                        candidate = extract_json_object(raw)
                        candidate["id"] = candidate_id
                        # Enforce provenance fields if the schema's existing structure supports them.
                        inp = candidate.get("input")
                        if isinstance(inp, dict):
                            ev = inp.get("evidence")
                            if isinstance(ev, dict):
                                ev["artifact_ref"] = url
                                ev["measurement_status"] = "documented"
                                if not ev.get("description"):
                                    ev["description"] = "Claim grounded in the cited official Python documentation page; not a runtime measurement."
                        errors_found = sorted(validator.iter_errors(candidate), key=lambda e: list(e.path))
                        if errors_found:
                            detail = "; ".join(
                                f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
                                for e in errors_found[:8]
                            )
                            raise ValueError("Schema validation failed: " + detail)

                        fingerprint = candidate_fingerprint(candidate)
                        candidate_text = norm(str(candidate.get("task", "")) + " " + str(candidate.get("instruction", "")))
                        duplicate = fingerprint in seen_fingerprints
                        if not duplicate:
                            for prior_text in seen_texts[-3000:]:
                                if candidate_text and prior_text and difflib.SequenceMatcher(None, candidate_text, prior_text).ratio() >= 0.92:
                                    duplicate = True
                                    break
                        if duplicate:
                            report["exact_or_near_duplicates"] += 1
                            errors_out.write(json.dumps({
                                "time_utc": utc_now(), "source_url": url,
                                "candidate_id": candidate_id, "stage": "deduplication",
                                "error": "Exact or high-similarity candidate rejected from output."
                            }, ensure_ascii=False) + "\n")
                            break

                        # Keep provenance and review state in existing schema fields only.
                        output.write(json.dumps(candidate, ensure_ascii=False) + "\n")
                        output.flush()
                        report["generated"] += 1
                        report["schema_valid"] += 1
                        seen_fingerprints.append(fingerprint)
                        seen_texts.append(candidate_text)
                        processed_urls.add(url)
                        break
                    except Exception as e:
                        last_error = repr(e)
                        if attempt < MAX_RETRIES:
                            time.sleep(1 + attempt)
                else:
                    report["generation_errors"] += 1
                    report["schema_invalid"] += 1
                    errors_out.write(json.dumps({
                        "time_utc": utc_now(), "source_url": url,
                        "relative_path": row.get("relative_path", ""),
                        "candidate_id": candidate_id, "stage": "generate_validate",
                        "error": last_error or "unknown failure"
                    }, ensure_ascii=False) + "\n")

            if page_idx % max(1, args.batch_size) == 0 or page_idx == len(eligible):
                report["updated_at_utc"] = utc_now()
                REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
                print(
                    f"Pages {page_idx}/{len(eligible)} | generated={report['generated']} "
                    f"| rejected_duplicates={report['exact_or_near_duplicates']} "
                    f"| errors={report['generation_errors']}"
                )
    finally:
        output.close()
        errors_out.close()

    report["finished_at_utc"] = utc_now()
    report["total_staged_candidates"] = len(load_jsonl(CANDIDATES_PATH))
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nBULK GENERATION COMPLETE")
    print(json.dumps(report, indent=2))
    print(f"\nCandidates: {CANDIDATES_PATH}")
    print(f"Report: {REPORT_PATH}")
    print(f"Errors: {ERRORS_PATH}")
    print("\nThese are staged drafts, not training-approved records.")
    print("The main dataset and manifest were not modified.")

if __name__ == "__main__":
    main()
