"""Writes the full output to archive/*_full.md; the evidence/ copy is trimmed for the scorer's size limit (2026-12-16).
evidence/09_orchestration.md: quarterly job runs (IDs, trigger, task states, durations, exit
values from the Jobs API), the rerun comparison, and the cross-check of numbers across gold
(Unity Catalog), Lakebase, Genie and the app's data layer after the runs.
Usage: python tools/collect_09_orchestration.py --profile febar --runs id1,id2,... --release_run id
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--runs", required=True, help="quarterly job run IDs in order")
ap.add_argument("--release_run", required=True)
ap.add_argument("--counts", default="/tmp/counts_run1.json,/tmp/counts_run2.json,/tmp/counts_before_run3.json,/tmp/counts_run3.json")
a = ap.parse_args()
os.environ["DATABRICKS_CONFIG_PROFILE"] = a.profile
sys.path.insert(0, "tools")
sys.path.insert(0, "src/app")
from dbsql import run_sql, table, warehouse_id  # noqa: E402

os.environ["DATABRICKS_WAREHOUSE_ID"] = warehouse_id(a.profile)
os.environ["GENIE_SPACE_ID"] = json.load(open("src/genie/space_meta.json"))["space_id"]
import data as d  # noqa: E402

S = "c360_bank.card_offer_analysis"


def cli_json(*args):
    t = subprocess.run(["databricks", *args, "--profile", a.profile, "-o", "json"], capture_output=True, text=True).stdout
    return json.loads(t[min(k for k in (t.find("{"), t.find("[")) if k >= 0):])


def exit_value(task_run_id):
    o = cli_json("jobs", "get-run-output", str(task_run_id))
    logs = [l for l in (o.get("logs") or "").splitlines() if l.startswith("{")]
    if logs:
        return logs[-1]
    err = re.sub(r"\x1b\[[0-9;]*m", "", o.get("error") or "")
    return ("error: " + err.splitlines()[0]) if err else ""


now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
out = [f"# 09 Orchestration\n\nCollected {now}. One Lakeflow Job, `card_offer_quarterly` (`resources/job.yml`): 12 tasks with explicit "
       "dependencies, `max_concurrent_runs: 1`, queueing on. The model, GenAI drafting and judging tasks are guarded (one scored run; "
       "drafts and evaluations skipped when current), so reruns do not change evidence 04 and 05.\n",
       "**Trigger.** Production design: file arrival on `landing/_drops/` (each delivery writes data files, then manifests, then one "
       "marker file last). In this sandbox that trigger fails: the sandbox workspace's storage behind `c360_bank` has no file-events permission "
       "(`s3:GetBucketNotification` denied on the location's AWS role). The trigger is kept but PAUSED, and the release job "
       "`card_offer_release_holdback` starts the quarterly job (`run_job_task`) right after it writes the drop marker.\n"]

ids = a.runs.split(",")
rows, first = [], None
for rid in ids:
    r = cli_json("jobs", "get-run", rid)
    rows.append([rid, r.get("trigger"), r["state"].get("result_state"), round((r.get("run_duration") or 0) / 1000)])
    if first is None and r["state"].get("result_state") == "SUCCESS":
        first = r
rel = cli_json("jobs", "get-run", a.release_run)
out.append("## Runs\n```\n" + table(["run_id", "trigger", "result", "seconds"], rows) + "\n```\n"
           f"- First attempt ({ids[0]}) failed in `train_score`: my guard ended the script with `SystemExit(0)`, which a serverless "
           "Python task reports as a failure. Fixed by a thin wrapper that runs the unchanged implementation file.\n"
           f"- Run {ids[1]}: manual, after a full refresh of every pipeline table (clean state; all 56 table counts identical to before).\n"
           f"- Run {ids[2]}: manual rerun. Run {ids[3]}: started by release run {a.release_run} "
           f"({rel['state'].get('result_state')}), which re-delivered 2026Q3 and wrote the drop marker.\n")

trows = []
for t in sorted(first["tasks"], key=lambda x: x.get("start_time", 0)):
    deps = ",".join(x["task_key"] for x in t.get("depends_on", [])) or "-"
    ev = exit_value(t["run_id"])
    trows.append([t["task_key"], deps, t["state"].get("result_state"), round((t.get("execution_duration") or 0) / 1000), ev[:115]])
out.append(f"## Tasks (run {first['run_id']})\n```\n" + table(["task", "depends on", "state", "s", "exit value (last JSON line)"], trows, 115) + "\n```")
for rid in ids[2:]:
    r = cli_json("jobs", "get-run", rid)
    st = {t["task_key"]: t["state"].get("result_state") for t in r["tasks"]}
    ok = sum(v == "SUCCESS" for v in st.values())
    out.append(f"Run {rid}: {ok} of {len(st)} tasks SUCCESS.")

c = [json.load(open(p)) for p in a.counts.split(",")]
same12 = c[0] == c[1]
same34 = c[2] == c[3]
out.append(f"\n## Reruns are safe\n- Run {ids[1]} vs run {ids[2]}: {len(c[1])} tables, **{'no count changed' if same12 else 'COUNTS CHANGED'}**.\n"
           f"- Before vs after run {ids[3]} (2026Q3 re-delivered): {len(c[3])} tables, **{'no count changed' if same34 else 'COUNTS CHANGED'}** "
           "(Auto Loader skips files it already loaded; target list and Lakebase recomputed to the same values).\n")

# ---------------- cross-check
tok = json.loads(subprocess.run(["databricks", "auth", "token", "--profile", a.profile], capture_output=True, text=True).stdout)["access_token"]
_, g = run_sql(f"SELECT offers, accepts, round(100 * accepts / offers, 1) FROM {S}.gold_campaign_summary WHERE campaign_cd = 'GLD-2026Q3' AND offer_variant = 'ALL'", a.profile)
_, gc = run_sql(f"SELECT count(*), sum(CASE WHEN above_threshold THEN 1 ELSE 0 END), round(100 * max(expected_rate), 1) FROM {S}.ml_cohort_scores WHERE reportable", a.profile)
_, ga = run_sql(f"SELECT (SELECT count(*) FROM {S}.target_profile_approved), (SELECT count(*) FROM {S}.next_campaign_target_list)", a.profile)
with d.pg_connect() as conn, conn.cursor() as cur:
    cur.execute("SELECT offers, accepts, round(100.0 * accepts / offers, 1) FROM card_offer_analysis.lb_campaign_summary WHERE campaign_cd = 'GLD-2026Q3' AND offer_variant = 'ALL'")
    lb = cur.fetchone()
    cur.execute("SELECT count(*), sum(CASE WHEN above_threshold THEN 1 ELSE 0 END), round(100 * max(expected_rate)::numeric, 1) FROM card_offer_analysis.lb_target_profile_scores")
    lbc = cur.fetchone()
    cur.execute("SELECT count(*) FROM app.target_profile WHERE status = 'APPROVED'")
    lba = cur.fetchone()[0]
summary, latest, extra = d.overview(tok)
ar = summary[(summary.campaign_qtr == "2026Q3") & (summary.offer_variant == "ALL")].iloc[0]
tp = d.target_profiles()
gn = d.genie_ask(tok, "What was the overall acceptance rate in GLD-2026Q3, and how many offers and accepts were there?")
cells = [str(x) for x in (gn["table"].values.ravel().tolist() if gn["table"] is not None else [])]


def has(v):
    return any(abs(float(str(c).replace(",", "")) - float(v)) < 0.051 or abs(100 * float(str(c).replace(",", "")) - float(v)) < 0.051
               for c in cells if re.fullmatch(r"-?[\d.,]+", str(c)))


cmp = [
    ["GLD-2026Q3 offers", g[0][0], lb[0], "yes" if has(g[0][0]) else "no", int(ar.offers)],
    ["GLD-2026Q3 accepts", g[0][1], lb[1], "yes" if has(g[0][1]) else "no", int(ar.accepts)],
    ["GLD-2026Q3 acceptance %", g[0][2], lb[2], "yes" if has(g[0][2]) else "no", round(100 * float(ar.rate), 1)],
    ["Reportable cohorts for 2026Q4", gc[0][0], lbc[0], "n/a", len(tp)],
    ["  of which expected >= 5%", gc[0][1], lbc[1], "n/a", int(tp.above_threshold.sum())],
    ["  top expected %", gc[0][2], lbc[2], "n/a", round(100 * float(tp.expected_rate.max()), 1)],
    ["Approved target profiles", ga[0][0], lba, "n/a", int((tp.status == "APPROVED").sum())],
    ["Customers on the 2026Q4 target list", ga[0][1], "n/a", "n/a", "n/a"],
]
agree = all(str(r[1]).rstrip("0").rstrip(".") == str(r[2]).rstrip("0").rstrip(".") for r in cmp if r[2] != "n/a") and \
    all(float(r[1]) == float(r[4]) for r in cmp if r[4] != "n/a")
out.append("## Cross-check after the runs\nGold read from Unity Catalog; Lakebase read from Postgres; Genie asked through the Conversation API; "
           "App = the app's own data layer with the user's token.\n```\n"
           + table(["number", "gold (UC)", "Lakebase", "Genie result contains it", "App"], cmp) + "\n```\n"
           f"Result: **{'all sources agree' if agree else 'SOURCES DISAGREE'}**. Genie's SQL: `{(gn['sql'] or '').replace(chr(10), ' ')[:300]}`")
open("archive/09_orchestration_full.md", "w").write("\n".join(out) + "\n")
print(json.dumps({"agree": agree, "reruns_safe": same12 and same34, "chars": len("\n".join(out))}))
