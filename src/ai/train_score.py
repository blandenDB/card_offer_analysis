"""Train, evaluate and batch-score the Gold offer propensity model (EVAL_PROTOCOL.md section 8: one scored run).
Thin guard: decides whether the step must run, then runs train_score_impl.py unchanged (same arguments).
A serverless Python task treats SystemExit as a failure, so the guard never exits early."""

import argparse
import json
import os
import runpy
import sys

from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--allow_rerun", default="false")
a, _ = ap.parse_known_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
skip = spark.catalog.tableExists(f"{S}.ml_eval_results") and a.allow_rerun.lower() != "true"
reason = "scored run already exists (EVAL_PROTOCOL section 8); pass --allow_rerun true with a dated note"
if skip:
    print(json.dumps({"skipped": True, "reason": reason}))
else:
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    runpy.run_path(os.path.join(here, "train_score_impl.py"), run_name="__main__")
