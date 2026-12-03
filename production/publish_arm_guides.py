from pathlib import Path
import argparse, tempfile, shutil, json, time

parser = argparse.ArgumentParser(
    description="Publish inspected pose PNGs and their completed connectivity report."
)
parser.add_argument("work", type=Path)
parser.add_argument("stage", type=Path)
parser.add_argument("pairs", nargs="+", help="character/action")
args = parser.parse_args()
root, staging = args.work, args.stage
for pair in args.pairs:
    actor, action = pair.split("/")
    source = staging / pair
    report = json.loads((source / "arm-qa.json").read_text())
    assert (
        report["frames"] == 17
        and len(report["photographs"]) >= 3
        and report["min_wrist_connected"]
        and report["min_forearm_median_coverage"] > 0.52
    )
    dest = root / "registered-poses" / pair
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=dest.parent, prefix=".arm-ready-"))
    for i in range(17):
        shutil.copy2(source / f"{i:02d}.png", tmp / f"{i:02d}.png")
    meta = json.loads((source / "candidate.json").read_text())
    meta.update(visual_review=True, qa="arm-qa.json")
    shutil.copy2(source / "arm-qa.json", tmp / "arm-qa.json")
    (tmp / "source.json").write_text(json.dumps(meta, indent=2) + "\n")
    if dest.exists():
        dest.rename(dest.with_name(".old-" + action + "-" + str(time.time_ns())))
    tmp.rename(dest)
    print("published", pair)
