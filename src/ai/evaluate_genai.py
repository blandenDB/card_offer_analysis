"""Evaluate the GenAI drafts (MLflow GenAI judges and the number check).
Thin guard: decides whether the step must run, then runs evaluate_genai_impl.py unchanged (same arguments).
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
ap.add_argument("--iteration", default="1")
ap.add_argument("--skip_if_done", default="false")
a, _ = ap.parse_known_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
skip = a.skip_if_done.lower() == "true" and spark.catalog.tableExists(f"{S}.genai_eval_results") and \
    spark.sql(f"SELECT count(*) FROM {S}.genai_eval_results WHERE iteration = {int(a.iteration)}").collect()[0][0] > 0
reason = f"iteration {a.iteration} already evaluated"
if skip:
    print(json.dumps({"skipped": True, "reason": reason}))
else:
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    runpy.run_path(os.path.join(here, "evaluate_genai_impl.py"), run_name="__main__")
