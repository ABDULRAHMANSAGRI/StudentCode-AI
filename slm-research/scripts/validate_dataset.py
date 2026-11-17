import csv,json
from pathlib import Path
from jsonschema import Draft202012Validator
R=Path(__file__).resolve().parents[1]
s=json.loads((R/"configs/dataset_schema.json").read_text(encoding="utf-8"))
v=Draft202012Validator(s); p=R/"data/raw/performance_dataset_candidates.jsonl"
rows=[]; errors=[]
for ln,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
 try: r=json.loads(line)
 except json.JSONDecodeError as e: errors.append(f"line {ln}: {e}"); continue
 rows.append(r)
 for e in v.iter_errors(r): errors.append(f"line {ln} {r.get('id')}: {e.message}")
ids=[r["id"] for r in rows]
if len(ids)!=len(set(ids)): errors.append("duplicate IDs")
for r in rows:
 for e in r["expected_output"]["evidence"]:
  if e["evidence_index"]>=len(r["input"]["evidence"]): errors.append(f"{r['id']}: bad evidence index")
with (R/"data/raw/dataset_manifest.csv").open(newline="",encoding="utf-8") as f: m=list(csv.DictReader(f))
if {x["id"] for x in m}!=set(ids): errors.append("manifest IDs mismatch")
print(f"records={len(rows)} manifest_rows={len(m)} structural_errors={len(errors)}")
for e in errors[:40]: print("-",e)
raise SystemExit(1 if errors else 0)
