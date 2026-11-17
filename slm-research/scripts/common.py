import json, os, re
from pathlib import Path
from dotenv import load_dotenv
from jsonschema import validate
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
def cfg(): return json.loads((ROOT/"configs_review_config.json").read_text(encoding="utf-8"))
def readj(path):
    out=[]
    with open(path,encoding="utf-8") as f:
        for n,line in enumerate(f,1):
            if line.strip():
                try: out.append(json.loads(line))
                except Exception as e: raise ValueError(f"Bad JSON line {n}: {e}")
    return out
def writej(path,rows):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8") as f:
        for x in rows: f.write(json.dumps(x,ensure_ascii=False)+"\n")
def rid(r): return str(r.get("id") or r.get("record_id") or "")
def source(r):
    vals=[]
    for k in ("track","source_track","dataset_track","source","dataset_source","origin"):
        if isinstance(r.get(k),str): vals.append(r[k].lower())
    m=r.get("metadata")
    if isinstance(m,dict):
        vals += [str(m[k]).lower() for k in ("track","source","dataset_source","origin") if isinstance(m.get(k),str)]
    i=rid(r).upper()
    if any("track_c" in v or "track c" in v or "track-c" in v for v in vals) or i.startswith(tuple(x.upper() for x in cfg()["source_rules"]["track_c_id_prefixes"])): return "track_c"
    if any("track_d" in v or "track d" in v or "track-d" in v for v in vals) or i.startswith(tuple(x.upper() for x in cfg()["source_rules"]["track_d_id_prefixes"])): return "track_d"
    return "existing"
SCHEMA={"type":"object","required":["record_id","reviewer","scores","issues","unsupported_claims","missing_information","suggested_corrections","evidence_assessment","confidence","verdict","review_summary"],"properties":{
"record_id":{"type":"string"},"reviewer":{"enum":["claude","openai","gemini"]},
"scores":{"type":"object","required":["technical_correctness","code_correctness","complexity_accuracy","evidence_quality","recommendation_quality","validation_quality","educational_value"],"properties":{k:{"type":"integer","minimum":1,"maximum":5} for k in ["technical_correctness","code_correctness","complexity_accuracy","evidence_quality","recommendation_quality","validation_quality","educational_value"]},"additionalProperties":False},
"issues":{"type":"array","items":{"type":"object","required":["severity","field","problem","explanation"],"properties":{"severity":{"enum":["low","medium","high","critical"]},"field":{"type":"string"},"problem":{"type":"string"},"explanation":{"type":"string"}},"additionalProperties":False}},
"unsupported_claims":{"type":"array","items":{"type":"string"}},"missing_information":{"type":"array","items":{"type":"string"}},"suggested_corrections":{"type":"array","items":{"type":"string"}},
"evidence_assessment":{"type":"object","required":["evidence_type","measurements_verified","notes"],"properties":{"evidence_type":{"enum":["measured","documented","synthetic","unknown","mixed"]},"measurements_verified":{"type":"boolean"},"notes":{"type":"string"}},"additionalProperties":False},
"confidence":{"enum":["low","medium","high"]},"verdict":{"enum":["pass","review","fail"]},"review_summary":{"type":"string"}},"additionalProperties":False}
def parse(s):
    s=(s or "").strip()
    if s.startswith("```"): s=re.sub(r"^```(?:json)?\s*","",s); s=re.sub(r"\s*```$","",s)
    try: return json.loads(s)
    except Exception:
        m=re.search(r"\{.*\}",s,re.S)
        if not m: raise
        return json.loads(m.group())
