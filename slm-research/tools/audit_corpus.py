#!/usr/bin/env python3
"""First-pass corpus audit for the Python/Django performance SLM. Standard library only."""
import argparse, csv, hashlib, json, re, sys
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

VERSION = "1.0.0"
REQUIRED = ["artifact_id","content","content_sha256","relative_path","repository_key","repository_commit","curation_category"]
TOPICS = {
 "python_performance":[r"\bcprofile\b",r"\bprofiling\b",r"\bpyperf\b",r"\btimeit\b",r"\btracemalloc\b",r"\bperformance\b",r"\bbenchmark(?:ing)?\b",r"\bmemory\b",r"\basyncio\b",r"\bthreading\b",r"\bmultiprocessing\b"],
 "django_orm_database":[r"\bqueryset\b",r"\bselect_related\b",r"\bprefetch_related\b",r"\bn\+1\b",r"\bquery plan\b",r"\bexplain\b",r"\bindexes?\b",r"\btransactions?\b",r"\borm\b",r"\bdatabase\b",r"\bslow quer(?:y|ies)\b"],
 "web_request_response":[r"\bmiddleware\b",r"\brequest\b",r"\bresponse\b",r"\bwsgi\b",r"\basgi\b",r"\bgunicorn\b",r"\buvicorn\b",r"\bthroughput\b",r"\blatency\b",r"\bhttp\b"],
 "caching":[r"\bcach(?:e|ing|es)\b",r"\bredis\b",r"\bmemcached\b",r"\bcache invalidation\b"],
 "profiling_tools":[r"\bpyinstrument\b",r"\bscalene\b",r"\bmemray\b",r"\bflame graph\b",r"\bhot ?spots?\b",r"\bcpu profile\b",r"\bmemory profile\b"],
 "benchmark_methodology":[r"\bpyperformance\b",r"\bpyperf\b",r"\bbenchmark(?:ing)?\b",r"\bwarm[- ]?up\b",r"\bvariance\b",r"\bconfidence interval\b",r"\bp95\b",r"\bp99\b",r"\breproducib(?:le|ility)\b"],
 "deployment_readiness":[r"\bdeployment\b",r"\bproduction\b",r"\bdebug\s*=\s*false\b",r"\ballowed_hosts\b",r"\bsecret_key\b",r"\bdocker\b",r"\bhealth check\b",r"\breadiness\b",r"\bgunicorn\b",r"\buvicorn\b"],
 "observability":[r"\bopentelemetry\b",r"\btracing\b",r"\bmetrics\b",r"\blogging\b",r"\btelemetry\b",r"\bspans?\b",r"\bmonitoring\b",r"\balert(?:s|ing)?\b"],
 "testing_validation":[r"\btests?\b",r"\bregression\b",r"\bpytest\b",r"\bunit test\b",r"\bload test\b",r"\bstress test\b",r"\bvalidation\b",r"\bbenchmark suite\b"],
}
NOISE = ["/.git/","/node_modules/","/vendor/","/third_party/","/third-party/","/.venv/","/venv/","/__pycache__/","/site-packages/","/dist/","/build/","/coverage/","/.tox/","/.pytest_cache/","/.mypy_cache/"]
LOCKS = {"package-lock.json","yarn.lock","pnpm-lock.yaml","poetry.lock","uv.lock","pipfile.lock"}
DOC_HINTS = ("/doc/","/docs/","/documentation/","/howto/","/tutorial/","/reference/","/library/","/faq/")

def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as f:
        for n,line in enumerate(f,1):
            if line.strip():
                try: yield n,json.loads(line)
                except json.JSONDecodeError as e: yield n,{"__error__":str(e),"__raw__":line[:300]}

def norm(s): return (s or "").replace("\\","/").lower()
def csv_write(path, rows, fields):
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(rows)
def topic_hits(text):
    low=text.lower()
    return [t for t,patterns in TOPICS.items() if any(re.search(p,low,re.I) for p in patterns)]
def source_type(r):
    p=norm(str(r.get("relative_path",""))); c=str(r.get("curation_category","")).lower(); repo=r.get("repository_key","")
    if any(x in "/"+p for x in DOC_HINTS): return "documentation_path"
    if "test" in p.split("/") or "test" in c: return "test_or_fixture"
    if "benchmark" in c or repo in {"pyperformance","pyperf","asv","framework_benchmarks"}: return "benchmarking"
    if "profil" in c or repo in {"pyinstrument","scalene","memray"}: return "profiling_tool"
    if "observability" in c or repo=="opentelemetry_demo": return "observability_deployment"
    if "config" in c: return "configuration"
    if "implementation" in c: return "implementation"
    return "other_source"

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--corpus",required=True); ap.add_argument("--inventory")
    ap.add_argument("--out",default="corpus_audit_output"); ap.add_argument("--sample-per-topic",type=int,default=20)
    a=ap.parse_args(); corpus=Path(a.corpus).expanduser().resolve(); out=Path(a.out).expanduser().resolve(); out.mkdir(parents=True,exist_ok=True)
    if not corpus.exists(): print("ERROR: corpus not found:",corpus,file=sys.stderr); return 2
    stats=Counter(); repos=Counter(); cats=Counter(); exts=Counter(); topics=Counter(); missing=Counter(); ids=Counter(); hashes=Counter()
    hash_bad=[]; parse_bad=[]; review=[]; decisions=[]; samples=defaultdict(list); bytes_total=0; short=0
    allowed={"cpython","django","pyperformance","pyperf","asv","pyinstrument","scalene","memray","opentelemetry_demo","framework_benchmarks","django_debug_toolbar"}
    for line_no,r in read_jsonl(corpus):
        stats["nonblank_lines"]+=1
        if "__error__" in r: stats["parse_errors"]+=1; parse_bad.append({"line_no":line_no,"error":r["__error__"],"preview":r.get("__raw__","")}); continue
        stats["parsed_records"]+=1
        for k in REQUIRED:
            if k not in r or r[k] in (None,""): missing[k]+=1
        aid=str(r.get("artifact_id","")); stored=str(r.get("content_sha256","")); content=r.get("content","")
        if not isinstance(content,str): content=str(content); stats["non_string_content"]+=1
        ids[aid]+=1; hashes[stored]+=1; bytes_total+=len(content.encode("utf-8"))
        repo=str(r.get("repository_key","unknown")); cat=str(r.get("curation_category","unknown")); ext=str(r.get("file_extension","unknown")); path=str(r.get("relative_path",""))
        repos[repo]+=1; cats[cat]+=1; exts[ext]+=1
        actual=hashlib.sha256(content.encode("utf-8")).hexdigest()
        if stored and stored!=actual: stats["hash_mismatches"]+=1; hash_bad.append({"artifact_id":aid,"relative_path":path,"stored_hash":stored,"calculated_hash":actual})
        p="/"+norm(path).strip("/")+"/"; base=norm(path).split("/")[-1]
        reasons=[]
        if repo not in allowed: reasons.append("unknown_repository")
        if len(content.strip())<300: short+=1; reasons.append("short_content_review")
        if any(x in p for x in NOISE): reasons.append("noise_path_review")
        if base in LOCKS: reasons.append("dependency_lockfile_review")
        hits=topic_hits(path+"\n"+cat+"\n"+content[:20000])
        for t in hits:
            topics[t]+=1
            if len(samples[t])<max(0,a.sample_per_topic):
                samples[t].append({"artifact_id":aid,"repository_key":repo,"repository_commit":r.get("repository_commit"),"relative_path":path,"curation_category":cat,"matched_topic":t,"content_preview":re.sub(r"\s+"," ",content[:500]).strip(),"content_sha256":stored})
        if not hits: reasons.append("no_topic_keyword_match_manual_relevance_check")
        st=source_type(r)
        if st=="other_source": reasons.append("source_type_uncertain")
        review_decision="NEEDS_REVIEW" if reasons else "KEEP_CANDIDATE"
        decisions.append({"artifact_id":aid,"repository_key":repo,"relative_path":path,"curation_category":cat,"source_type_hint":st,"matched_topics":";".join(hits),"automated_suggestion":review_decision,"human_decision":"","decision_reason":";".join(reasons),"review_notes":"","content_sha256":stored})
        if reasons:
            review.append({"artifact_id":aid,"repository_key":repo,"repository_commit":r.get("repository_commit"),"relative_path":path,"file_extension":ext,"curation_category":cat,"source_type_hint":st,"content_chars":len(content),"matched_topics":";".join(hits),"review_reason":";".join(reasons),"suggested_decision":"NEEDS_REVIEW","review_decision":"","review_notes":"","content_sha256":stored})
    total=max(1,stats["parsed_records"])
    coverage=[{"topic":t,"records_with_keyword_match":n,"percent_of_corpus":round(100*n/total,2),"interpretation":"Heuristic match only; inspect samples before claiming substantive coverage."} for t,n in sorted(topics.items())]
    expected={"Python runtime and profiling":"python_performance","Django ORM/query optimization":"django_orm_database","Database performance and indexes":"django_orm_database","Caching":"caching","Request/response, middleware, WSGI/ASGI":"web_request_response","Benchmark methodology":"benchmark_methodology","Profiler interpretation":"profiling_tools","Deployment and production configuration":"deployment_readiness","Observability (metrics, logs, traces)":"observability","Validation and regression testing":"testing_validation","Security/privacy for application data":None}
    have={x["topic"]:x for x in coverage}
    for label,key in expected.items():
        n=topics.get(key,0) if key else 0
        have[label]={"topic":label,"records_with_keyword_match":n,"percent_of_corpus":round(100*n/total,2),"interpretation":"Preliminary keyword coverage; security/privacy needs a dedicated manual audit."}
    coverage=list(have.values()); coverage.sort(key=lambda x:x["topic"].lower())
    csv_write(out/"topic_coverage_report.csv",coverage,["topic","records_with_keyword_match","percent_of_corpus","interpretation"])
    csv_write(out/"file_review_queue.csv",review,["artifact_id","repository_key","repository_commit","relative_path","file_extension","curation_category","source_type_hint","content_chars","matched_topics","review_reason","suggested_decision","review_decision","review_notes","content_sha256"])
    csv_write(out/"corpus_audit_decisions.csv",decisions,["artifact_id","repository_key","relative_path","curation_category","source_type_hint","matched_topics","automated_suggestion","human_decision","decision_reason","review_notes","content_sha256"])
    csv_write(out/"hash_mismatches.csv",hash_bad,["artifact_id","relative_path","stored_hash","calculated_hash"])
    (out/"parse_errors.json").write_text(json.dumps(parse_bad,indent=2),encoding="utf-8")
    with (out/"topic_samples.jsonl").open("w",encoding="utf-8") as f:
        for t in sorted(samples):
            for x in samples[t]: f.write(json.dumps(x,ensure_ascii=False)+"\n")
    report={"audit_version":VERSION,"created_at_utc":datetime.now(timezone.utc).isoformat(),"input_corpus":str(corpus),"parsed_records":stats["parsed_records"],"parse_errors":stats["parse_errors"],"missing_required_field_counts":dict(missing),"duplicate_artifact_ids":sum(n-1 for n in ids.values() if n>1),"duplicate_content_hashes":sum(n-1 for n in hashes.values() if n>1),"hash_mismatches":stats["hash_mismatches"],"records_under_300_chars":short,"records_flagged_for_manual_review":len(review),"content_bytes":bytes_total,"records_by_repository":dict(repos),"records_by_category":dict(cats),"records_by_extension":dict(exts),"topic_keyword_match_counts":dict(topics),"limitations":["Topic matches are heuristic, not proof of substantive coverage.","No keyword match does not prove a topic is absent.","This script does not verify technical correctness or legal training permission.","Do not automatically delete flagged records; review them first."],"overall_status":"STRUCTURAL_AUDIT_AND_HEURISTIC_TOPIC_SCAN_ONLY"}
    (out/"corpus_audit_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print("Audit complete:",out)
    print("Records:",stats["parsed_records"],"| parse errors:",stats["parse_errors"],"| missing required fields:",sum(missing.values()))
    print("Duplicate IDs:",sum(n-1 for n in ids.values() if n>1),"| duplicate hashes:",sum(n-1 for n in hashes.values() if n>1),"| hash mismatches:",stats["hash_mismatches"])
    print("Flagged for manual review:",len(review))
    return 0
if __name__=="__main__": raise SystemExit(main())
