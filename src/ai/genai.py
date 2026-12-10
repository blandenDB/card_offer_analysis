"""GenAI drafts (write-ups and top-20 cohort explanations).
Thin guard: decides whether the step must run, then runs genai_impl.py unchanged (same arguments).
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
ap.add_argument("--prompt_version", default="v1")
ap.add_argument("--skip_if_current", default="false")
a, _ = ap.parse_known_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
skip, reason = False, ""
if a.skip_if_current.lower() == "true" and spark.catalog.tableExists(f"{S}.genai_cohort_explanations"):
    cur = {tuple(r) for r in spark.sql(f"SELECT offer_variant, geo_type, income_band, credit_tier FROM {S}.ml_cohort_scores WHERE reportable_rank <= 20").collect()}
    have = {tuple(r) for r in spark.sql(f"SELECT offer_variant, geo_type, income_band, credit_tier FROM {S}.genai_cohort_explanations WHERE prompt_version = 'a2-{a.prompt_version}'").collect()}
    skip, reason = cur == have, f"drafts for prompt {a.prompt_version} are current (same top-20 cohorts)"
if skip:
    print(json.dumps({"skipped": True, "reason": reason}))
else:
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    runpy.run_path(os.path.join(here, "genai_impl.py"), run_name="__main__")
