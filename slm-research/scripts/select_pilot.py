
import random
from common import ROOT, cfg, readj, writej, source, rid

c = cfg()
rows = readj(ROOT / c["input_file"])

if not rows:
    raise SystemExit("Training candidate file is empty or missing.")

# Extract the actual record from the wrapper.
normalized = []

for wrapper in rows:
    record = wrapper.get("record")

    if not isinstance(record, dict):
        raise SystemExit(
            "A dataset entry does not contain a valid record object."
        )

    if not record.get("id") and not record.get("record_id"):
        raise SystemExit(
            "A nested record is missing id/record_id."
        )

    item = dict(record)
    item["_source_track"] = wrapper.get("track")
    item["_source_name"] = wrapper.get("source")
    normalized.append(item)

groups = {
    "existing": [],
    "track_c": [],
    "track_d": []
}

for item in normalized:
    track = str(item.get("_source_track", "")).lower()

    if "track_c" in track or "track c" in track:
        groups["track_c"].append(item)
    elif "track_d" in track or "track d" in track:
        groups["track_d"].append(item)
    else:
        groups["existing"].append(item)

n = c["pilot_size_per_source"]

counts = {k: len(v) for k, v in groups.items()}

if any(v < n for v in counts.values()):
    raise SystemExit(
        f"Cannot select 10 records per source. Counts: {counts}"
    )

rng = random.Random(c["seed"])
pilot = []

for group in ("existing", "track_c", "track_d"):
    for item in rng.sample(groups[group], n):
        item["_pilot_source"] = group
        pilot.append(item)

rng.shuffle(pilot)

output = ROOT / c["output_dir"] / "pilot_30.jsonl"
writej(output, pilot)

print(f"Created {len(pilot)} pilot records.")
print("Source distribution:", counts)
print("Original dataset remains unchanged.")
