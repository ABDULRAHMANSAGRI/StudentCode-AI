#!/usr/bin/env python3
"""
Consolidate Track A-D candidate records and run first-pass automated review.
Original files are read-only. This script does NOT certify technical correctness.
Run from project root:
  python scripts/consolidate_review.py --track-a "trackA_pilot_django_cpython(2).zip" --track-b "labeling_dataset(1).zip"
"""
import argparse, csv, hashlib, json, re, zipfile
from pathlib import Path
from collections import Counter
from jsonschema import Draft202012Validator

ROOT = Path.cwd()
OUT = ROOT / "data" / "consolidation_review"
OUT.mkdir(parents=True, exist_ok=True)
SCHEMA_PATH = ROOT / "configs" / "dataset_schema.json"

def read_jsonl_text(text):
    rows=[]
    for n,line in enumerate(text.splitlines(),1):
        if not line.strip(): continue
        try:
            obj=json.loads(line)
            if isinstance(obj,dict): rows.append(obj)
        except Exception:
            pass
    return rows

def read_jsonl_file(path):
    try: return read_jsonl_text(path.read_text(encoding="utf-8-sig"))
    except Exception: return []

def iter_project_jsonl():
    roots=[ROOT/"data"/"final_track_c", ROOT/"data"/"final_track_d",
           ROOT/"data"/"staging", ROOT/"data"/"raw"]
    seen=set()
    for base in roots:
        if not base.exists(): continue
        for f in base.rglob("*.jsonl"):
            if OUT in f.parents or f in seen: continue
            seen.add(f)
            # Avoid source corpora and documentation section collections.
            if f.name in {"cleaned_corpus.jsonl","sections.jsonl","documents.jsonl","file_inventory.jsonl"}:
                continue
            yield f

def zip_jsonl_rows(zip_path, preferred_names=()):
    if not zip_path: return []
    zp=Path(zip_path)
    if not zp.exists():
        print(f"WARNING: ZIP not found: {zp}")
        return []
    result=[]
    with zipfile.ZipFile(zp) as z:
        names=[n for n in z.namelist() if n.lower().endswith(".jsonl")]
        names.sort(key=lambda n: (0 if any(x in n.lower() for x in preferred_names) else 1, len(n)))
        for name in names:
            # Track B's documentation sections are source material, not task records.
            if "sections.jsonl" in name.lower() or "documents.jsonl" in name.lower():
                continue
            try:
                rows=read_jsonl_text(z.read(name).decode("utf-8-sig"))
                if rows:
                    result.extend(rows)
            except Exception:
                continue
    return result

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"))

def getid(r):
    return str(r.get("id","")).strip()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--track-a", default="")
    ap.add_argument("--track-b", default="")
    args=ap.parse_args()
    if not SCHEMA_PATH.exists():
        raise SystemExit(f"Missing schema: {SCHEMA_PATH}")
    schema=json.loads(SCHEMA_PATH.read_text(encoding="utf-8-sig"))
    validator=Draft202012Validator(schema)

    sources=[]
    # Track A archive: extract task-shaped JSONL records if present.
    for label, zp in [("track_a",args.track_a),("track_b",args.track_b)]:
        rows=zip_jsonl_rows(zp, ("git_commit_dataset","candidate","task"))
        for r in rows: sources.append((label, r, str(zp)))
    # Existing project JSONL candidates.
    for f in iter_project_jsonl():
        label="track_c" if "track_c" in str(f).lower() else "track_d" if "track_d" in str(f).lower() else "existing"
        for r in read_jsonl_file(f): sources.append((label,r,str(f.relative_to(ROOT))))

    # Preserve all source rows in a combined inventory; deduplicate only exact records.
    exact_seen={}
    unique=[]
    duplicates=[]
    for track,r,source in sources:
        digest=hashlib.sha256(canonical(r).encode("utf-8")).hexdigest()
        if digest in exact_seen:
            duplicates.append({"track":track,"id":getid(r),"source":source,"duplicate_of":exact_seen[digest]["id"],"reason":"exact_record_duplicate"})
            continue
        exact_seen[digest]={"id":getid(r),"source":source}
        unique.append((track,r,source,digest))

    id_counts=Counter(getid(r) for _,r,_,_ in unique if getid(r))
    rows_by_status={"approved_candidate":[],"needs_review":[],"rejected":[]}
    report=[]
    for track,r,source,digest in unique:
        errors=list(validator.iter_errors(r))
        reasons=[]
        rid=getid(r)
        if errors:
            reasons.append("schema_invalid")
        if not rid:
            reasons.append("missing_id")
        if rid and id_counts[rid] > 1:
            reasons.append("duplicate_id_across_records")
        task=str(r.get("task",""))
        category=str(r.get("category",""))
        if not task or not category:
            reasons.append("missing_task_or_category")
        evidence=r.get("input",{}).get("evidence",[]) if isinstance(r.get("input"),dict) else []
        if not evidence:
            reasons.append("no_evidence_items")
        if isinstance(evidence,list) and any(isinstance(e,dict) and e.get("measurement_status")=="synthetic" for e in evidence):
            reasons.append("synthetic_evidence")
        # All generated Track C/D rows are candidates, not approved training data.
        if track in ("track_c","track_d"):
            reasons.append("synthetic_track_candidate_pending_review")
        # Track A/B source artifacts are not task-shaped unless they satisfy schema.
        if track in ("track_a","track_b") and errors:
            reasons.append("source_material_not_task_record")
        if errors:
            status="rejected"
        elif any(x in reasons for x in ("duplicate_id_across_records","no_evidence_items","synthetic_track_candidate_pending_review")):
            status="needs_review"
        else:
            status="needs_review" if reasons else "approved_candidate"
        row={"track":track,"id":rid,"source":source,"status":status,"reasons":reasons,"schema_error_count":len(errors),"record":r}
        rows_by_status[status].append(row)
        report.append({k:row[k] for k in ("track","id","source","status","reasons","schema_error_count")})

    def write_jsonl(path, objects):
        with path.open("w",encoding="utf-8") as f:
            for x in objects: f.write(json.dumps(x,ensure_ascii=False)+"\n")
    for status,items in rows_by_status.items():
        write_jsonl(OUT/f"{status}.jsonl",[x["record"] for x in items])
    write_jsonl(OUT/"combined_unique_candidates.jsonl",[{"track":t,"source":s,"record":r} for t,r,s,d in unique])
    write_jsonl(OUT/"exact_duplicates.jsonl",duplicates)
    with (OUT/"review_report.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=["track","id","source","status","reasons","schema_error_count"])
        w.writeheader()
        for x in report:
            x=dict(x); x["reasons"]="; ".join(x["reasons"]); w.writerow(x)
    summary={
      "input_records":len(sources),"unique_exact_records":len(unique),
      "exact_duplicates":len(duplicates),
      "status_counts":{k:len(v) for k,v in rows_by_status.items()},
      "track_counts":dict(Counter(t for t,_,_,_ in unique)),
      "note":"Automated triage only. Schema validity is not technical correctness. No record is certified training-ready."
    }
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print("\nCONSOLIDATION AND FIRST-PASS REVIEW COMPLETE")
    print(json.dumps(summary,indent=2))
    print(f"\nOutputs: {OUT.relative_to(ROOT)}")
    print("Original source files were not modified.")

if __name__=="__main__": main()
