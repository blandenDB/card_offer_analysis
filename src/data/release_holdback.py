"""Release one held-back period into the landing volume, as if the quarterly files had
just arrived. Data files are copied first and each system's MANIFEST_*.json last, so a
file arrival trigger never sees a manifest before its data. Rerun-safe: an existing
copy of the period in landing is replaced."""

import argparse
import glob
import json
import os
import shutil

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--period", required=True)
args = ap.parse_args()
root = f"/Volumes/{args.catalog}/{args.schema}"
src_dirs = sorted(glob.glob(f"{root}/holdback/*/{args.period}"))
if not src_dirs:
    raise SystemExit(f"period {args.period} not found in holdback")

copied = []
for src in src_dirs:
    system = src.split("/")[-2]
    dst = f"{root}/landing/{system}/{args.period}"
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    names = sorted(os.listdir(src))
    for n in [n for n in names if not n.startswith("MANIFEST_")] + [n for n in names if n.startswith("MANIFEST_")]:
        shutil.copy(f"{src}/{n}", f"{dst}/{n}")
        copied.append(f"{system}/{args.period}/{n}")

print(json.dumps({"period": args.period, "files_copied": len(copied), "files": copied}))
