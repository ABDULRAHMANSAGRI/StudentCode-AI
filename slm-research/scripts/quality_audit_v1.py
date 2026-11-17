#!/usr/bin/env python3
"""Fast content-quality triage for consolidated task candidates.
Run from project root:
  python scripts/quality_audit_v1.py
Does not approve records or modify source/consolidation files.
"""
import csv, json, re, hashlib
from pathlib import Path
from collections import Counter
from jsonschema import Draft202012Validator

ROOT=Path.cwd()
BASE=ROOT/"data"/"consolidation_review_v2"
INFILE=BASE/"combined_unique_task_candidates.jsonl"
SCHEMA=ROOT/"configs"/"dataset_schema.json"
OUT=ROOT/"data"/"quality_audit_v1"
OUT.mkdir(parents=True,exist_ok=True)

def norm(s):
    return re.sub(r"\s+"," ",str(s or "").strip().lower())

def load_jsonl(path):
    rows=[]
    with path.open(encoding="utf-8-sig") as f:
        for line_no,line in enumerate(f,1):
            if line.strip():
                try: rows.append(json.loads(line))
                except Exception: pass
    return rows

def flatten_text(x):
    if isinstance(x,str): return x
    if isinstance(x,dict): return " ".join(flatten_text(v) for v in x.values())
    if isinstance(x,list): return " ".join(flatten_text(v) for v in x)
    return ""

def main():
    if not INFILE.exists(): raise SystemExit(f"Missing {INFILE}")
    if not SCHEMA.exists(): raise SystemExit(f"Missing {SCHEMA}")
    schema=json.loads(SCHEMA.read_text(encoding="utf-8-sig"))
    validator=Draft202012Validator(schema)
    wrapped=load_jsonl(INFILE)
    records=[x.get("record",{}) for x in wrapped]
    instructions=Counter(norm(r.get("instruction")) for r in records if norm(r.get("instruction")))
    code_hashes = Counter(
    hashlib.sha256(code.encode("utf-8")).hexdigest()
    for r in records
    for inp in [r.get("input") if isinstance(r.get("input"), dict) else {}]
    for code in [inp.get("code")]
    if isinstance(code, str) and code.strip()
)
    rows=[]; high=[]; medium=[]; low=[]
    for item,r in zip(wrapped,records):
        reasons=[]; score=0
        errs=list(validator.iter_errors(r))
        if errs: reasons.append("schema_invalid"); score+=10
        ins=norm(r.get("instruction"))
        if not ins: reasons.append("instruction_missing"); score+=5
        elif len(ins)<35: reasons.append("instruction_very_short"); score+=2
        if instructions.get(ins,0)>=20: reasons.append("instruction_repeated_20_plus_times"); score+=3
        inp=r.get("input") if isinstance(r.get("input"),dict) else {}
        context=inp.get("context")
        if not context or context=={}: reasons.append("context_empty"); score+=2
        evidence=inp.get("evidence") if isinstance(inp.get("evidence"),list) else []
        if not evidence: reasons.append("evidence_missing"); score+=4
        if evidence and all(isinstance(e,dict) and e.get("measurement_status") in ("unknown","synthetic") for e in evidence):
            reasons.append("evidence_not_measured_or_documented"); score+=2
        code=inp.get("code")
        if code is not None and str(code).strip() and len(str(code).strip())<25:
            reasons.append("code_sample_very_short"); score+=1
        codehash=hashlib.sha256(str(code).encode()).hexdigest() if code else ""
        if codehash and code_hashes[codehash]>=5:
            reasons.append("code_sample_repeated_5_plus_times"); score+=3
        out=r.get("expected_output") if isinstance(r.get("expected_output"),dict) else {}
        for field in ("summary","findings","likely_causes","recommendations","validation_steps"):
            val=out.get(field)
            if val in (None,"",[]): reasons.append("expected_output_"+field+"_missing"); score+=2
        full=norm(flatten_text(r))
        if any(t in full for t in ("todo","placeholder","lorem ipsum","insert here","replace this")):
            reasons.append("placeholder_text_detected"); score+=4
        track=item.get("track","unknown")
        if track in ("track_c","track_d"): reasons.append("synthetic_generation_track")
        # This is a triage priority, not a correctness judgement.
        if score>=7: priority="high"
        elif score>=3: priority="medium"
        else: priority="low"
        row={"id":r.get("id",""),"track":track,"source":item.get("source",""),
             "priority":priority,"risk_score":score,"reasons":"; ".join(dict.fromkeys(reasons)) or "no_automatic_flags",
             "task":r.get("task",""),"category":r.get("category","")}
        rows.append(row)
        {"high":high,"medium":medium,"low":low}[priority].append(row)
    with (OUT/"quality_audit_report.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()) if rows else ["id","track","source","priority","risk_score","reasons","task","category"])
        w.writeheader(); w.writerows(rows)
    for name,items in (("high_priority_review.csv",high),("medium_priority_review.csv",medium),("low_priority_review.csv",low)):
        with (OUT/name).open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0].keys()) if rows else ["id","track","source","priority","risk_score","reasons","task","category"])
            w.writeheader(); w.writerows(items)
    summary={"records_audited":len(rows),"priority_counts":{"high":len(high),"medium":len(medium),"low":len(low)},
             "repeated_instruction_patterns_20_plus":sum(1 for n in instructions.values() if n>=20),
             "note":"Automated triage only. Low priority does not mean technically correct or training-approved. Human review is still required for correctness, especially real-world claims and safety-sensitive records."}
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print("\nQUALITY AUDIT COMPLETE")
    print(json.dumps(summary,indent=2))
    print(f"\nReports: {OUT.relative_to(ROOT)}")
    print("No source records were modified. No training approval was granted.")

if __name__=="__main__": main()
