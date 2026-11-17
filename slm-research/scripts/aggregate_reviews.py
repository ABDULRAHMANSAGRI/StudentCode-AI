import json
from collections import Counter
from common import ROOT,cfg,readj,writej,rid
c=cfg(); d=ROOT/c["output_dir"]; pilot=readj(d/"pilot_30.jsonl"); by={}
for name in ("claude","openai","gemini"):
    p=d/"individual_reviews"/f"{name}.jsonl"
    if p.exists():
        for row in readj(p):
            if row.get("status")=="success": by.setdefault(row["record_id"],{})[name]=row["review"]
allrows=[]; queue=[]; counts=Counter()
for rec in pilot:
    ident=rid(rec); rev=by.get(ident,{}); missing=[x for x in ("claude","openai","gemini") if x not in rev]
    verdicts=[x["verdict"] for x in rev.values()]
    critical=any(any(i["severity"]=="critical" for i in x["issues"]) for x in rev.values())
    fails=verdicts.count("fail"); passes=verdicts.count("pass")
    if missing: decision="incomplete"; reason="Missing reviewers: "+", ".join(missing)
    elif critical: decision="investigate_critical"; reason="At least one critical issue."
    elif fails>=2: decision="fail_candidate"; reason="At least two reviewers returned fail."
    elif fails==1: decision="human_review"; reason="One reviewer returned fail."
    elif verdicts.count("review")>=2: decision="human_review"; reason="At least two reviewers returned review."
    elif passes==3: decision="pass_candidate"; reason="All three returned pass; not final approval."
    else: decision="human_review"; reason="Disagreement or no consensus."
    row={"record_id":ident,"pilot_source":rec.get("_pilot_source"),"decision":decision,"reason":reason,
         "reviewer_verdicts":{k:v["verdict"] for k,v in rev.items()},"reviews":rev,
         "evidence_warning":"AI review does not prove measurements. Preserve synthetic/documented/unknown labels."}
    allrows.append(row); counts[decision]+=1
    if decision!="pass_candidate": queue.append(row)
writej(d/"aggregated_reviews.jsonl",allrows); writej(d/"human_review_queue.jsonl",queue)
report={"pilot_records":len(pilot),"records_with_three_reviews":sum(len(x["reviews"])==3 for x in allrows),
        "decisions":dict(counts),"human_review_queue":len(queue),
        "warning":"Pass_candidate is not final training approval. Verify all critical/disputed records and a sample of passes."}
(d/"review_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report,indent=2))
