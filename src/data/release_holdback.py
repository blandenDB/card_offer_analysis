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
ap.add_argument("--source", default="holdback", help="holdback (first delivery) or landing (re-delivery of a period)")
args = ap.parse_args()
root = f"/Volumes/{args.catalog}/{args.schema}"
src_dirs = sorted(glob.glob(f"{root}/{args.source}/*/{args.period}"))
if args.source == "landing":  # re-delivery: copy to a temp area first, then back (same names, same content)
    import tempfile
    tmp = tempfile.mkdtemp()
    for sd in src_dirs:
        shutil.copytree(sd, f"{tmp}/{sd.split('/')[-2]}/{args.period}")
    src_dirs = sorted(glob.glob(f"{tmp}/*/{args.period}"))
if not src_dirs:
    raise SystemExit(f"period {args.period} not found in {args.source}")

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

# the drop is complete: write one marker last (the quarterly job's file-arrival trigger watches landing/_drops/)
from datetime import datetime, timezone
os.makedirs(f"{root}/landing/_drops", exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
marker = f"{root}/landing/_drops/{args.period}-{stamp}.done"
with open(marker, "w") as fh:
    json.dump({"period": args.period, "files": len(copied), "completed_utc": stamp}, fh)
print(json.dumps({"period": args.period, "files_copied": len(copied), "drop_marker": marker.split("/landing/")[1], "files": copied}))
