"""Role-play pre-flight (run 10 minutes before the session). Read-mostly; the only writes are the
demo owner's persona and resetting the demo record.

  python tools/preflight.py --profile febar                # full check, persona P1, reset demo record
  python tools/preflight.py --profile febar --persona P2   # switch the demo owner to P2 (mid-demo)

Checks: no new data since the evidence (latest quarterly run and key counts), app RUNNING and
answering, demo record PROPOSED with empty owner and notes. Never prints tokens or emails.
"""
import argparse, json, os, subprocess, sys
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "app"))
from dbsql import run_sql  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--persona", choices=["P1", "P2"], default="P1")
ap.add_argument("--demo_key", default="GLD-2026Q4|GAS_GROCERIES|Suburban|50K_100K|PR")
ap.add_argument("--evidence_run", default="969487604621273", help="quarterly run the evidence was collected from")
a = ap.parse_args()
os.environ["DATABRICKS_CONFIG_PROFILE"] = a.profile
S = "c360_bank.card_offer_analysis"
P = {"P1": ("P1_EXECUTIVE", "ALL"), "P2": ("P2_REGIONAL_ANALYST", "Southwest Wake")}[a.persona]
run_sql(f"""UPDATE {S}.entitlements SET persona = '{P[0]}', allowed_region = '{P[1]}', contact_access = false,
            sensitive_access = false, updated_at = current_timestamp() WHERE principal = current_user()""", a.profile)
out = {"persona": P[0]}
if a.persona == "P2":
    print(json.dumps(out | {"next": "click 'Refresh my access' in the app"}))
    raise SystemExit(0)


def cli_json(*args):
    t = subprocess.run(["databricks", *args, "--profile", a.profile, "-o", "json"], capture_output=True, text=True).stdout
    return json.loads(t[min(k for k in (t.find("{"), t.find("[")) if k >= 0):])


job = [j["job_id"] for j in cli_json("jobs", "list") if j["settings"]["name"] == "card_offer_quarterly"][0]
latest = cli_json("jobs", "list-runs", "--job-id", str(job), "--limit", "1")[0]["run_id"]
_, c = run_sql(f"""SELECT (SELECT count(*) FROM {S}.bronze_campaign_offer), (SELECT count(*) FROM {S}.next_campaign_target_list),
                          (SELECT count(*) FROM {S}.ml_cohort_scores WHERE reportable)""", a.profile)
out["no_new_data"] = str(latest) == a.evidence_run and [int(x) for x in c[0]] == [380000, 20000, 106]
out["counts"] = [int(x) for x in c[0]]
app = cli_json("apps", "get", "card-offer-app")
tok = json.loads(subprocess.run(["databricks", "auth", "token", "--profile", a.profile], capture_output=True, text=True).stdout)["access_token"]
r = requests.get(app["url"] + "/_stcore/health", headers={"Authorization": f"Bearer {tok}"}, timeout=60)
out["app"] = f"{app.get('app_status', {}).get('state')} health {r.status_code}"
import data as d  # noqa: E402
with d.pg_connect() as conn, conn.cursor() as cur:
    cur.execute("""UPDATE app.target_profile SET status = 'PROPOSED', owner = NULL, notes = NULL, decided_at = NULL,
                   updated_by = 'demo reset (pre-flight)' WHERE profile_key = %s
                   AND (status <> 'PROPOSED' OR owner IS NOT NULL OR notes IS NOT NULL)""", (a.demo_key,))
    out["demo_record_reset"] = cur.rowcount == 1
    cur.execute("SELECT status, owner, notes FROM app.target_profile WHERE profile_key = %s", (a.demo_key,))
    out["demo_record"] = cur.fetchone()
    conn.commit()
out["ready"] = out["no_new_data"] and out["app"].startswith("RUNNING health 200") and out["demo_record"][0] == "PROPOSED"
print(json.dumps(out, default=str))
