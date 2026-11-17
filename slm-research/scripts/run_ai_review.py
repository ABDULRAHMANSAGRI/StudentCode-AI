import os,time,argparse
from litellm import completion
from jsonschema import validate
from common import ROOT,cfg,readj,writej,SCHEMA,parse,rid
P={"claude":("ANTHROPIC_API_KEY","ANTHROPIC_REVIEW_MODEL"),"openai":("OPENAI_API_KEY","OPENAI_REVIEW_MODEL"),"gemini":("GEMINI_API_KEY","GEMINI_REVIEW_MODEL")}
def main():
    a=argparse.ArgumentParser(); a.add_argument("--reviewer",choices=["all","claude","openai","gemini"],default="all"); args=a.parse_args()
    c=cfg(); d=ROOT/c["output_dir"]; pilot=readj(d/"pilot_30.jsonl")
    reviewers=list(P) if args.reviewer=="all" else [args.reviewer]
    missing=[]
    for r in reviewers:
        for env in P[r]:
            if not os.getenv(env): missing.append(env)
    if missing: raise SystemExit("Missing .env values: "+", ".join(missing)+". All three keys are required for --reviewer all.")
    errs=[]; outdir=d/"individual_reviews"; outdir.mkdir(parents=True,exist_ok=True)
    for reviewer in reviewers:
        keyenv,modelenv=P[reviewer]; model=os.environ[modelenv]
        system=(ROOT/"prompts"/f"{reviewer}.txt").read_text(encoding="utf-8")
        outfile=outdir/f"{reviewer}.jsonl"; done={}
        if outfile.exists():
            for old in readj(outfile):
                if old.get("status")=="success": done[old["record_id"]]=old
        for ix,record in enumerate(pilot,1):
            ident=rid(record)
            if ident in done: continue
            user="Review this record. Return JSON only.\nRECORD:\n"+__import__("json").dumps(record,ensure_ascii=False,indent=2)
            ok=False
            for attempt in range(1,int(os.getenv("MAX_RETRIES","3"))+1):
                try:
                    resp=completion(model=model,messages=[{"role":"system","content":system},{"role":"user","content":user}],
                      temperature=float(os.getenv("TEMPERATURE","0")),max_tokens=int(os.getenv("MAX_OUTPUT_TOKENS","1200")),
                      timeout=int(os.getenv("REQUEST_TIMEOUT","120")))
                    obj=parse(resp.choices[0].message.content); obj["record_id"]=ident; obj["reviewer"]=reviewer
                    validate(instance=obj,schema=SCHEMA)
                    done[ident]={"record_id":ident,"reviewer":reviewer,"model":model,"status":"success","review":obj}
                    ok=True; break
                except Exception as e:
                    errs.append({"record_id":ident,"reviewer":reviewer,"attempt":attempt,"error":str(e)})
                    time.sleep(min(2**attempt,12))
            if not ok: done[ident]={"record_id":ident,"reviewer":reviewer,"model":model,"status":"error","error":errs[-1]["error"]}
            writej(outfile,list(done.values()))
            print(f"{reviewer}: {ix}/{len(pilot)} {ident} {'OK' if ok else 'ERROR'}")
    if errs: (d/"api_errors.json").write_text(__import__("json").dumps(errs,indent=2),encoding="utf-8")
    print("Finished. Run: python scripts/aggregate_reviews.py")
if __name__=="__main__": main()
