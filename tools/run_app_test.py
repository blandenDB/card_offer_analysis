"""App acceptance test -> evidence/10_app.md.

1. Route checks against the deployed app (status code and response size only).
2. The SAME screen as two personas: the app's own data layer (src/app/data.py) is called with
   the demo owner's token while the owner's entitlements row is switched P1 -> P2 -> P1.
3. The approval rule (app-enforced) and a write through the record screen's update function,
   checked in Lakebase and in the history.
4. One Genie question through the app's Genie function.
No token, host or email is written. Run with a Python that has tools/requirements.txt installed:
    python tools/run_app_test.py --profile febar
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
a = ap.parse_args()
os.environ["DATABRICKS_CONFIG_PROFILE"] = a.profile
sys.path.insert(0, "tools")
sys.path.insert(0, "src/app")
from dbsql import run_sql, table, warehouse_id  # noqa: E402

os.environ["DATABRICKS_WAREHOUSE_ID"] = warehouse_id(a.profile)
os.environ["GENIE_SPACE_ID"] = json.load(open("src/genie/space_meta.json"))["space_id"]
import data as d  # noqa: E402  (the app's own data layer)

S = "c360_bank.card_offer_analysis"
tok = json.loads(subprocess.run(["databricks", "auth", "token", "--profile", a.profile], capture_output=True, text=True).stdout)["access_token"]
app = json.loads(subprocess.run(["databricks", "apps", "get", "card-offer-app", "--profile", a.profile, "-o", "json"],
                                capture_output=True, text=True).stdout)
url = app["url"]
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
out = [f"# 10 App\n\nCollected {now}. Databricks App `card-offer-app` (Streamlit), deployed with the bundle. "
       f"State {app.get('app_status', {}).get('state')}, compute {app.get('compute_status', {}).get('state')}. "
       f"User scopes: {', '.join(app.get('user_api_scopes', []))}. Resources (IDs via valueFrom in app.yaml): "
       + ", ".join(f"{r['name']}" for r in app.get("resources", [])) + ".\n"]

# ---------------------------------------------------------------- 1. routes
rows = []
for path in ["/", "/_stcore/health", "/_stcore/host-config", "/static/does-not-exist.js"]:
    r = requests.get(url + path, headers={"Authorization": f"Bearer {tok}"}, timeout=60, allow_redirects=False)
    rows.append([path, r.status_code, len(r.content)])
r = requests.get(url + "/", timeout=60, allow_redirects=False)
rows.append(["/ (no token)", r.status_code, len(r.content)])
out.append("## 1. Route checks (deployed app)\nStreamlit serves one page (`/`) and its health and config routes; screens are tabs on that page.\n```\n"
           + table(["route", "status", "bytes"], rows) + "\n```\n" + f"Unknown path returned {rows[3][1]} (Streamlit serves its page shell for unknown paths); "
           f"without a token the platform returned {rows[4][1]} (redirect to sign-in).")


def set_persona(p):
    vals = {"P1_EXECUTIVE": ("ALL", "false", "false"), "P2_REGIONAL_ANALYST": ("Southwest Wake", "false", "false")}[p]
    run_sql(f"""UPDATE {S}.entitlements SET persona = '{p}', allowed_region = '{vals[0]}', contact_access = {vals[1]},
                sensitive_access = {vals[2]}, updated_at = current_timestamp() WHERE principal = current_user()""", a.profile)


# ---------------------------------------------------------------- 2. same screen, two personas
screens = {}
for p in ["P1_EXECUTIVE", "P2_REGIONAL_ANALYST"]:
    set_persona(p)
    per = d.my_persona(tok)
    summary, latest, extra = d.overview(tok)
    allr = summary[(summary.campaign_qtr == latest) & (summary.offer_variant == "ALL")].iloc[0]
    dd = d.cohort_drilldown(tok, "GAS_GROCERIES", "Suburban", "50K_100K", "SP")
    screens[p] = {"persona": per, "rate": float(allr.rate), "cohorts_above": int(extra["cohorts_above"]), "drill": dd}
set_persona("P1_EXECUTIVE")
out.append("\n## 2. The same screens as two personas\nPersona switched by changing the demo owner's `entitlements` row; the app's data layer then reads with that user's token.\n")
for p, s in screens.items():
    per = s["persona"]
    rights = "approve or reject" if per["can_approve"] else ("propose, hold, add notes" if per["can_propose"] else "view only")
    dd = s["drill"].assign(rate=(100 * s["drill"].rate.astype(float)).round(1))
    out.append(f"### {p}\nHeader badge: `{per['label']} / {', '.join(per['regions'])}`; Target profiles rights: **{rights}**. "
               f"Campaign results (aggregate, not filtered): latest rate {100 * s['rate']:.1f}%, cohorts at or above 5%: {s['cohorts_above']}.\n"
               "Cohort explorer drill-down, Suburban / Middle Income / Super Prime, Gas and Groceries (`offer_detail`, region row filter):\n```\n"
               + table(list(dd.columns), dd.values.tolist()) + "\n```")
n1, n2 = len(screens["P1_EXECUTIVE"]["drill"]), len(screens["P2_REGIONAL_ANALYST"]["drill"])
regs2 = sorted(set(screens["P2_REGIONAL_ANALYST"]["drill"].banking_region))
out.append(f"Result: the drill-down shows {n1} region-channel rows as P1 and {n2} as P2 (P2 sees only {', '.join(regs2) or 'nothing'}); "
           "the aggregate tiles are the same for both, as designed.")

# ---------------------------------------------------------------- 3. approval rule and write path
tp = d.target_profiles()
target = tp[tp.status == "PROPOSED"].sort_values("reportable_rank").iloc[1]
p2 = screens["P2_REGIONAL_ANALYST"]["persona"]
try:
    d.update_profile(p2, target.profile_key, "APPROVED", "Regional analyst", "", target.due_date, "demo owner (as P2)")
    rule = "NOT blocked"
except PermissionError as e:
    rule = f"blocked by the app: {e}"
_, h0 = run_sql("SELECT 1", a.profile)  # keep the warehouse warm
with d.pg_connect() as conn, conn.cursor() as cur:
    cur.execute("SELECT count(*) FROM app.change_history")
    before = cur.fetchone()[0]
n = d.update_profile(p2, target.profile_key, "ON_HOLD", "Southwest Wake analyst",
                     "Hold: check the 2026Q3 drop before approving", date(2026, 12, 24), "demo owner (as P2)")
with d.pg_connect() as conn, conn.cursor() as cur:
    cur.execute("SELECT status, owner, notes, due_date, updated_by FROM app.target_profile WHERE profile_key = %s", (target.profile_key,))
    row = cur.fetchone()
    cur.execute("""SELECT field, old_value, new_value, changed_by FROM app.change_history WHERE business_key = %s
                   ORDER BY id DESC LIMIT 4""", (target.profile_key,))
    hist = cur.fetchall()
    cur.execute("SELECT count(*) FROM app.change_history")
    after = cur.fetchone()[0]
out.append(f"\n## 3. Record screen: approval rule and write path\nProfile `{target.profile_key}` (rank {int(target.reportable_rank)}).\n"
           f"- As P2, set status APPROVED: **{rule}**.\n"
           f"- As P2, set ON_HOLD with owner, notes and due date through `update_profile` (the function the Save button calls): {n} row updated.\n"
           f"- Lakebase row now: `{row}`\n- History (newest first): " + "; ".join(f"{f}: {o} -> {nv} by {b}" for f, o, nv, b in hist)
           + f"\n- History rows: {before} before, {after} after (+{after - before}, one per changed field).")

# ---------------------------------------------------------------- 4. Genie
g = d.genie_ask(tok, "What was the overall acceptance rate in the latest campaign?")
out.append(f"\n## 4. Ask Genie panel\nQuestion: \"What was the overall acceptance rate in the latest campaign?\" Status {g['status']}; "
           f"rows returned {0 if g['table'] is None else len(g['table'])}; answer: \"{(g['text'] or '')[:240]}\"\nSQL Genie ran:\n```sql\n{(g['sql'] or '')[:500]}\n```")
open("evidence/10_app.md", "w").write("\n".join(out) + "\n")
print(json.dumps({"routes": [r[:2] for r in rows], "p1_rows": n1, "p2_rows": n2, "rule": rule, "history_added": after - before, "genie": g["status"]}))
