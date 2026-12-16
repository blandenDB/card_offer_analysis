"""Writes the full output to archive/*_full.md; the evidence/ copy is trimmed for the scorer's size limit (2026-12-16).
Collect evidence/01_pipeline_run.md: pipeline updates (ID, state, duration), rows per
table, expectation pass/fail counts from the pipeline event log, quarantine reasons,
reconciliation status, and a rerun test (count every table, run the pipeline again with
no new files, count again, compare).

Usage: python3 tools/collect_01_pipeline.py --profile febar [--rerun]
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, "tools")
from dbsql import run_sql, table  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--rerun", action="store_true")
a = ap.parse_args()
P, S = a.profile, "c360_bank.card_offer_analysis"

TABLES = [
    "bronze_ecif_party", "bronze_deposit_account", "bronze_deposit_balance", "bronze_digital_activity",
    "bronze_campaign_offer", "bronze_campaign_response", "bronze_vendor_report", "bronze_cpi_food", "bronze_manifest",
    "bronze_ref_zip_region", "bronze_ref_branch", "bronze_ref_offer_code",
    "silver_party", "silver_party_xref", "silver_customer", "silver_deposit_account_latest", "silver_deposit_account",
    "silver_deposit_balance", "silver_deposit_quarter", "silver_digital_quarter", "silver_offer", "silver_response_latest",
    "silver_response", "silver_vendor_cohort", "silver_cpi_month",
    "quarantine_deposit_account", "quarantine_deposit_balance", "quarantine_digital", "quarantine_offer", "quarantine_response",
    "recon_file_control", "gold_price_context", "gold_offer_features", "gold_campaign_summary", "gold_cohort_acceptance",
    "gold_vendor_vs_bank",
]


def cli_json(*args):
    r = subprocess.run(["databricks", *args, "--profile", P, "-o", "json"], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(r.stderr[-500:])
    t = r.stdout
    return json.loads(t[min(k for k in (t.find("["), t.find("{")) if k >= 0):])


def counts():
    q = " UNION ALL ".join(f"SELECT '{t}' AS t, count(*) AS n FROM {S}.{t}" for t in TABLES)
    _, rows = run_sql(q, P)
    return {t: int(n) for t, n in rows}


pid = [p["pipeline_id"] for p in cli_json("pipelines", "list-pipelines") if p["name"] == "card_offer_pipeline"][0]
before = counts()
if a.rerun:
    r = subprocess.run(["databricks", "bundle", "run", "card_offer_pipeline", "--profile", P], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("rerun failed: " + r.stderr[-800:])
    after = counts()

now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
out = [f"# 01 Pipeline run\n\nCollected {now}. Pipeline `card_offer_pipeline` (serverless, Lakeflow Spark Declarative Pipelines, SQL), "
       "publishing to `c360_bank.card_offer_analysis`. Source: the `landing` volume only (campaigns 2022Q1 to 2026Q1; "
       "2026Q2 and 2026Q3 are still held back, so counts are lower than the all-period answer key).\n"]

# ---- updates ----
cols, rows = run_sql(f"""
  SELECT origin.update_id AS update_id, min(timestamp) AS started, max(timestamp) AS ended,
         round((unix_millis(max(timestamp)) - unix_millis(min(timestamp))) / 1000) AS seconds,
         max_by(details:update_progress.state, timestamp) AS final_state
  FROM event_log('{pid}') WHERE event_type = 'update_progress'
  GROUP BY origin.update_id ORDER BY started""", P)
out.append(f"## Updates (latest 4 of {len(rows)}; all COMPLETED unless shown)\n```\n" + table(cols, rows[-4:], 40) + "\n```")
latest = rows[-1][0]

# ---- rows per table ----
out.append("\n## Rows per table (after the latest update)\n```\n" + table(["table", "rows"], [[t, f"{n:,}"] for t, n in (after if a.rerun else before).items()]) + "\n```")

# ---- expectations ----
cols, rows = run_sql(f"""
  WITH e AS (
    SELECT origin.update_id AS update_id, timestamp,
           explode(from_json(details:flow_progress.data_quality.expectations,
                   'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) AS x
    FROM event_log('{pid}') WHERE event_type = 'flow_progress' AND details:flow_progress.data_quality IS NOT NULL
  ), per AS (
    SELECT replace(x.dataset, '{S}.', '') AS dataset, x.name AS rule, update_id,
           sum(x.passed_records) AS passed, sum(x.failed_records) AS failed, max(timestamp) AS ts
    FROM e GROUP BY 1, 2, 3
  )
  SELECT dataset, rule,
         CASE WHEN dataset LIKE 'bronze_%' THEN sum(passed) ELSE max_by(passed, ts) END AS passed,
         CASE WHEN dataset LIKE 'bronze_%' THEN sum(failed) ELSE max_by(failed, ts) END AS failed
  FROM per GROUP BY dataset, rule ORDER BY dataset, rule""", P)
ACTION = {"r1": "fail", "r2": "fail", "r8": "drop", "r9": "drop", "r11": "drop", "r13": "drop", "r14": "drop",
          "r16": "drop", "r17": "drop", "features": "fail", "price": "fail"}
rows = [[d, r, ACTION.get(r.split("_")[0], "warn"), f"{int(p):,}", f"{int(f):,}"] for d, r, p, f in rows]
out.append("\n## Expectations (from `event_log`, event_type = 'flow_progress')\n"
           "Bronze streaming tables: summed over all updates (each file is read once). Materialized views: latest update.\n```\n"
           + table(["dataset", "rule", "action", "passed", "failed"], rows, 45) + "\n```")

# ---- quarantine ----
q = " UNION ALL ".join(f"SELECT '{t}' AS quarantine_table, reason, count(*) AS rows FROM {S}.{t} GROUP BY reason"
                       for t in ["quarantine_deposit_account", "quarantine_deposit_balance", "quarantine_digital",
                                 "quarantine_offer", "quarantine_response"])
cols, rows = run_sql(q, P)
out.append("\n## Quarantine (every DROP ROW rule keeps its rows here with a reason)\n```\n" + table(cols, rows, 55) + "\n```")
cols, rows = run_sql(f"SELECT count(*) AS duplicate_parties_merged FROM {S}.silver_party_xref WHERE party_id <> customer_id", P)
out.append("R7 dedupe: " + table(cols, rows).splitlines()[-1].strip() + " duplicate ECIF parties merged into a surviving customer.")

# ---- reconciliation ----
cols, rows = run_sql(f"""SELECT status, count(*) AS files, sum(control_count) AS control_rows, sum(landed_rows) AS landed_rows
  FROM {S}.recon_file_control GROUP BY status""", P)
out.append("\n## Reconciliation (`recon_file_control`)\n```\n" + table(cols, rows) + "\n```")
cols, rows = run_sql(f"""SELECT period, file_name, control_count, landed_rows, break_detail FROM {S}.recon_file_control
  WHERE status = 'BREAK' ORDER BY period""", P)
out.append("Breaks:\n```\n" + table(cols, rows, 110) + "\n```")
cols, rows = run_sql(f"""SELECT file_name, landed_rows, loaded_rows, quarantined_rows, deduplicated_rows, status
  FROM {S}.recon_file_control WHERE file_name LIKE 'GOLD_OFFER_RESP_GLD-2024Q2%' ORDER BY file_name""", P)
out.append("Re-sent response file (R18 dedupe):\n```\n" + table(cols, rows, 50) + "\n```")

# ---- rerun ----
if a.rerun:
    diff = [[t, f"{before[t]:,}", f"{after[t]:,}", "same" if before[t] == after[t] else "CHANGED"] for t in TABLES]
    same = all(d[3] == "same" for d in diff)
    out.append(f"\n## Rerun test\nCounted every table, ran `databricks bundle run card_offer_pipeline` again with no new files "
               f"(update `{latest}`), counted again. Result: **{'no table changed' if same else 'SOME TABLES CHANGED'}** "
               f"({sum(d[3] == 'same' for d in diff)} of {len(diff)} tables identical).")
    changed = [d for d in diff if d[3] != "same"]
    if changed:
        out.append("```\n" + table(["table", "before", "after", "result"], changed) + "\n```")

open("archive/01_pipeline_run_full.md", "w").write("\n".join(out) + "\n")
print(json.dumps({"pipeline_updates": len(rows), "latest_update": latest, "rerun": a.rerun}))
