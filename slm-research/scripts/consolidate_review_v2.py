#!/usr/bin/env python3
"""Consolidate task candidates and inventory Track A/B source archives.
Run from D:\\private_performance_slm:
python scripts/consolidate_review_v2.py --track-a "trackA_pilot_django_cpython(2).zip" --track-b "labeling_dataset(1).zip"
Original files are never modified. This is automated triage, not technical approval.
"""
import argparse, csv, hashlib, json, zipfile
from pathlib import Path
from collections import Counter
from jsonschema import Draft202012Validator

ROOT=Path.cwd()
OUT=ROOT/"data"/"consolidation_review_v2"
SCHEMA=ROOT/"configs"/"dataset_schema.json"

def jsonl_bytes(data):
    rows=[]
    for line in data.decode("utf-8-sig",errors="replace").splitlines():
        if line.strip():
            try:
                x=json.loads(line)
                if isinstance(x,dict): rows.append(x)
            except Exception: pass
    return rows

def load_zip_jsonl(zip_path, names):
    found={}
    with zipfile.ZipFile(zip_path) as z:
        for name in names:
            try: found[name]=jsonl_bytes(z.read(name))
            except KeyError: found[name]=[]
    return found

def read_jsonl(path):
    try: return jsonl_bytes(path.read_bytes())
    except Exception: return []

def dump_jsonl(path, rows):
    with path.open("w",encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row,ensure_ascii=False)+"\n")

def canon(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--track-a",required=True)
    ap.add_argument("--track-b",required=True)
    a=ap.parse_args()
    for f in (SCHEMA,Path(a.track_a),Path(a.track_b)):
        if not f.exists(): raise SystemExit(f"File not found: {f.resolve()}")
    OUT.mkdir(parents=True,exist_ok=True)
    schema=json.loads(SCHEMA.read_text(encoding="utf-8-sig"))
    validator=Draft202012Validator(schema)

    # Preserve Track A and Track B as source inventories, not task records.
    ta=load_zip_jsonl(a.track_a,["git_commit_dataset.jsonl"])
    tb=load_zip_jsonl(a.track_b,["labeling_dataset/sections.jsonl","labeling_dataset/documents.jsonl"])
    track_a=ta["git_commit_dataset.jsonl"]
    track_b_sections=tb["labeling_dataset/sections.jsonl"]
    track_b_docs=tb["labeling_dataset/documents.jsonl"]
    dump_jsonl(OUT/"track_a_git_commit_source_inventory.jsonl",track_a)
    dump_jsonl(OUT/"track_b_documentation_sections_source_inventory.jsonl",track_b_sections)
    dump_jsonl(OUT/"track_b_documentation_documents_source_inventory.jsonl",track_b_docs)

    # Load task-shaped JSONL candidates from project directories only.
    candidates=[]
    roots=[ROOT/"data"/"final_track_c",ROOT/"data"/"final_track_d",ROOT/"data"/"staging",ROOT/"data"/"raw"]
    for base in roots:
        if not base.exists(): continue
        for f in base.rglob("*.jsonl"):
            if OUT in f.parents: continue
            if f.name in {"cleaned_corpus.jsonl","sections.jsonl","documents.jsonl","file_inventory.jsonl"}: continue
            track="track_c" if "final_track_c" in str(f) else "track_d" if "final_track_d" in str(f) else "existing"
            for row in read_jsonl(f):
                candidates.append({"track":track,"source":str(f.relative_to(ROOT)),"record":row})

    # Exact duplicate removal; retain duplicate log and ID collision report.
    seen_hash={}
    unique=[]
    dup=[]
    for item in candidates:
        rec=item["record"]; h=hashlib.sha256(canon(rec).encode()).hexdigest()
        if h in seen_hash:
            dup.append({"track":item["track"],"source":item["source"],"id":rec.get("id"),"duplicate_of":seen_hash[h]})
        else:
            seen_hash[h]=rec.get("id")
            unique.append(item)
    id_counts=Counter(str(x["record"].get("id","")) for x in unique if x["record"].get("id"))
    statuses={"approved_candidate":[],"needs_review":[],"rejected":[]}
    report=[]
    for item in unique:
        r=item["record"]; errs=list(validator.iter_errors(r)); reasons=[]
        rid=str(r.get("id",""))
        if errs: reasons.append("schema_invalid")
        if not rid: reasons.append("missing_id")
        if rid and id_counts[rid]>1: reasons.append("duplicate_id_collision")
        inp=r.get("input") if isinstance(r.get("input"),dict) else {}
        ev=inp.get("evidence",[])
        if not ev: reasons.append("no_evidence_items")
        if any(isinstance(e,dict) and e.get("measurement_status") in ("synthetic","unknown") for e in ev):
            reasons.append("synthetic_or_unknown_evidence")
        if item["track"] in ("track_c","track_d"): reasons.append("generated_track_requires_content_review")
        # Schema-valid rows are never declared technically approved by this script.
        status="rejected" if errs else "needs_review"
        if any(x in reasons for x in ("duplicate_id_collision","no_evidence_items")): status="needs_review"
        statuses[status].append(item)
        report.append({"track":item["track"],"id":rid,"source":item["source"],"status":status,
                       "schema_error_count":len(errs),"reasons":"; ".join(reasons) if reasons else "manual_content_review_required"})
    for status,items in statuses.items():
        dump_jsonl(OUT/f"{status}.jsonl",[x["record"] for x in items])
    dump_jsonl(OUT/"combined_unique_task_candidates.jsonl",[
        {"track":x["track"],"source":x["source"],"record":x["record"]} for x in unique])
    dump_jsonl(OUT/"exact_duplicates.jsonl",dup)
    with (OUT/"review_report.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=["track","id","source","status","schema_error_count","reasons"])
        w.writeheader(); w.writerows(report)
    summary={
      "task_candidate_input_records":len(candidates),
      "unique_task_candidates":len(unique),
      "exact_duplicate_task_records":len(dup),
      "task_candidate_status_counts":{k:len(v) for k,v in statuses.items()},
      "task_candidate_track_counts":dict(Counter(x["track"] for x in unique)),
      "track_a_git_commit_source_records":len(track_a),
      "track_b_documentation_section_source_records":len(track_b_sections),
      "track_b_documentation_document_source_records":len(track_b_docs),
      "important":"Track A/B are stored as source inventories, not misrepresented as task records. All schema-valid task records still require content/technical review. No training approval is granted."
    }
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print("\nCONSOLIDATION V2 COMPLETE")
    print(json.dumps(summary,indent=2))
    print(f"\nOutput folder: {OUT.relative_to(ROOT)}")
    print("Original files were not modified.")

if __name__=="__main__": main()
