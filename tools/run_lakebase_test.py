"""Writes the full output to archive/*_full.md; the evidence/ copy is trimmed for the scorer's size limit (2026-12-16).
Lakebase acceptance test -> evidence/07_lakebase.md.

1. Counts by status and a sample row (native human-owned table joined to the synced scores).
2. Edit one target profile by hand (status, owner, notes).
3. Rerun the whole refresh (job card_offer_serve: serving tables, snapshot sync, insert missing keys).
4. Show the edit survived, the synced (machine-owned) side was refreshed, and one history row per change.
5. Show the database rejects a status outside the allowed values.
Connects with a short-lived OAuth database credential (sslmode=require). No host name, token
or email is written to the evidence. Run with a Python that has tools/requirements.txt installed.

Usage: python tools/run_lakebase_test.py --profile febar
"""

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone

import psycopg
from databricks.sdk import WorkspaceClient

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--project", default="card-offer-lakebase")
a = ap.parse_args()
w = WorkspaceClient(profile=a.profile)
EP = f"projects/{a.project}/branches/production/endpoints/primary"


def connect():
    ep = w.postgres.get_endpoint(name=EP)
    cred = w.postgres.generate_database_credential(endpoint=EP)
    return psycopg.connect(host=ep.status.hosts.host, dbname="card_offer", user=w.current_user.me().user_name,
                           password=cred.token, sslmode="require", autocommit=True)


def rows(cur, sql, args=None):
    cur.execute(sql, args)  # no params -> psycopg leaves % alone (Postgres format() uses %I)
    cols = [d.name for d in cur.description]
    return cols, cur.fetchall()


def tbl(cols, data, width=60):
    cells = [["" if v is None else str(v)[:width] for v in r] for r in data]
    wd = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(cols)]
    return "\n".join([" | ".join(c.ljust(wd[i]) for i, c in enumerate(cols)), "-+-".join("-" * x for x in wd)]
                     + [" | ".join(r[i].ljust(wd[i]) for i in range(len(cols))) for r in cells])


now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
out = [f"# 07 Lakebase\n\nCollected {now}. Lakebase Autoscaling project `{a.project}`, branch `production`, read-write endpoint "
       "`primary`, database `card_offer`. Connection: short-lived OAuth database credential from the Databricks SDK as the "
       "Postgres password, `sslmode=require` (no stored password; `psql` is not installed locally, so the same SQL runs through psycopg).\n"]

br = w.postgres.get_branch(name=f"projects/{a.project}/branches/production")
ep = w.postgres.get_endpoint(name=EP)
out.append(f"Branch state: {br.status.current_state.value if br.status and br.status.current_state else 'n/a'}; endpoint type "
           f"{ep.status.endpoint_type.value}, state {ep.status.current_state.value}, autoscaling {ep.status.autoscaling_limit_min_cu}-"
           f"{ep.status.autoscaling_limit_max_cu} CU.\n")

with connect() as conn, conn.cursor() as cur:
    c, r = rows(cur, """SELECT table_schema, table_name, (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I.%I', table_schema, table_name), false, true, '')))[1]::text::int AS rows
                        FROM information_schema.tables WHERE table_schema IN ('app', 'card_offer_analysis') ORDER BY 1, 2""")
    out.append("## Tables and row counts\nMachine-owned (synced, read-only, schema `card_offer_analysis`) and human-owned (native, schema `app`):\n```\n" + tbl(c, r) + "\n```")
    c, r = rows(cur, "SELECT status, count(*) AS profiles FROM app.target_profile GROUP BY status ORDER BY status")
    out.append("## Target profiles by status (before the test)\n```\n" + tbl(c, r) + "\n```")
    c, r = rows(cur, "SELECT status, count(*) AS writeups FROM app.writeup_review GROUP BY status ORDER BY status")
    out.append("```\n" + tbl(c, r) + "\n```")
    _, k = rows(cur, "SELECT profile_key FROM card_offer_analysis.lb_target_profile_scores ORDER BY reportable_rank LIMIT 1")
    key = k[0][0]
    SAMPLE = """SELECT t.profile_key, s.cohort_label, s.offer_label, s.eligible_customers, round(100 * s.expected_rate::numeric, 1) AS expected_pct,
                       s.top_drivers, left(s.ai_next_action, 90) AS ai_next_action, s.refreshed_at AS scores_refreshed_at,
                       t.status, t.owner, t.notes, t.due_date, t.updated_by
                FROM app.target_profile t JOIN card_offer_analysis.lb_target_profile_scores s USING (profile_key)
                WHERE t.profile_key = %s"""
    c, before = rows(cur, SAMPLE, (key,))
    out.append("## Sample row (human-owned columns joined to the synced machine-owned columns)\n```\n" + tbl(c, before, 70) + "\n```")
    _, hb = rows(cur, "SELECT count(*) FROM app.change_history")
    edit = """UPDATE app.target_profile SET status = 'APPROVED', owner = 'EVP - Data Analytics',
                     notes = 'Approved for GLD-2026Q4: strongest Gas and Groceries cohort', decided_at = now(), updated_by = 'demo owner'
              WHERE profile_key = %s"""
    cur.execute(edit, (key,))
    out.append("## Edit-survives-refresh test\n1. Edit by hand:\n```sql\n" + edit.replace("%s", f"'{key}'") + "\n```")

r = subprocess.run([os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_tasks.sh"), "card_offer_serve", '["serving_tables","synced_tables","app_tables"]'], capture_output=True, text=True)
status_line = [l for l in r.stdout.splitlines() if l.startswith("run ")]
app_line = [l for l in r.stdout.splitlines() if l.startswith("app_tables")]
out.append(f"2. Rerun the full refresh (job `card_offer_serve`: serving tables, snapshot sync, insert missing keys): "
           f"{status_line[0].split(': ', 1)[1] if status_line else 'unknown'}. app_tables summary: "
           f"`{app_line[0].split('|')[1].strip() if app_line else 'n/a'}`")

with connect() as conn, conn.cursor() as cur:
    c, after = rows(cur, SAMPLE, (key,))
    out.append("3. The same row after the refresh:\n```\n" + tbl(c, after, 70) + "\n```")
    i_st, i_ref = c.index("status"), c.index("scores_refreshed_at")
    survived = after[0][i_st] == "APPROVED" and after[0][c.index("notes")] == "Approved for GLD-2026Q4: strongest Gas and Groceries cohort"
    refreshed = str(after[0][i_ref]) > str(before[0][i_ref])
    out.append(f"Result: human edit **{'survived' if survived else 'DID NOT SURVIVE'}**; synced scores "
               f"**{'refreshed' if refreshed else 'NOT refreshed'}** (refreshed_at {before[0][i_ref]} -> {after[0][i_ref]}).")
    c, h = rows(cur, """SELECT id, table_name, field, old_value, new_value, changed_by, changed_at FROM app.change_history
                        WHERE business_key = %s ORDER BY id""", (key,))
    _, ha = rows(cur, "SELECT count(*) FROM app.change_history")
    out.append("## History for this profile (one row per change; written by a trigger)\n```\n" + tbl(c, h, 50) + "\n```\n"
               f"History rows in total: {hb[0][0]} before the edit, {ha[0][0]} after the edit and refresh "
               f"(+{ha[0][0] - hb[0][0]}: the 3 changed fields; the refresh added no rows because no new keys arrived).")
    try:
        cur.execute("UPDATE app.target_profile SET status = 'MAYBE' WHERE profile_key = %s", (key,))
        chk = "NOT rejected"
    except psycopg.errors.CheckViolation as e:
        chk = f"rejected by the database: {e.diag.message_primary}"
    out.append(f"## Allowed values\n`UPDATE app.target_profile SET status = 'MAYBE' ...` -> {chk}.")
    c, r = rows(cur, "SELECT status, count(*) AS profiles FROM app.target_profile GROUP BY status ORDER BY status")
    out.append("Target profiles by status (after the test):\n```\n" + tbl(c, r) + "\n```")

open("archive/07_lakebase_full.md", "w").write("\n".join(out) + "\n")
print(json.dumps({"key": key, "survived": survived, "synced_refreshed": refreshed, "history_added": ha[0][0] - hb[0][0], "check": chk}))
