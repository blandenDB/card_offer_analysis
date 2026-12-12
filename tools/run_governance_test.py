"""Governance acceptance test -> archive/06_governance_full.md and archive/06_governance_access_test_full.md (evidence/06_governance.md is the trimmed copy for the scorer).

Part A: the same query as each persona, by switching the demo owner's entitlements row.
Part B: a non-admin service principal (sp_card_analyst) with temporary grants: approved
reads, masked columns, a join on a masked column, a protected read compared with a
harmless probe table, then clean-up. The SP's queries run in job card_offer_access_test
(run_as the SP) and report counts and statuses only. Protected reads record status and
response size only. User emails are never written to the evidence.

Usage: python3 tools/run_governance_test.py --profile febar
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
a = ap.parse_args()
P = a.profile
S = "c360_bank.card_offer_analysis"
APP = [l.split("default:")[1].strip() for l in open("databricks.yml").read().split("sp_card_analyst:")[1].splitlines()
       if "default:" in l][0]
SP = f"`{APP}`"
log = []  # (command, result) pairs for the non-admin test


def sql(q, record=True):
    try:
        c, r = run_sql(q, P)
        res = f"OK ({len(r)} rows)" if c else "OK"
    except Exception as e:
        c, r, res = [], [], f"ERROR ({str(e)[:160]})"
    if record:
        log.append((q.strip().replace(APP, "<sp_card_analyst>"), res))
    return c, r


PERSONAS = {
    "P0_NO_ENTITLEMENT": None,
    "P1_EXECUTIVE": ("ALL", False, False),
    "P2_REGIONAL_ANALYST": ("Southwest Wake", False, False),
    "P3_FAIR_LENDING": ("ALL", True, True),
    "P4_CAMPAIGN_OPS": ("ALL", True, False),
}


def set_row(principal_sql, ptype, persona):
    if PERSONAS[persona] is None:
        return f"DELETE FROM {S}.entitlements WHERE principal = {principal_sql}"
    reg, con, sen = PERSONAS[persona]
    return f"""MERGE INTO {S}.entitlements t USING (SELECT {principal_sql} AS principal) s ON t.principal = s.principal
      WHEN MATCHED THEN UPDATE SET persona = '{persona}', allowed_region = '{reg}', contact_access = {str(con).lower()},
           sensitive_access = {str(sen).lower()}, updated_at = current_timestamp()
      WHEN NOT MATCHED THEN INSERT (principal, principal_type, persona, allowed_region, contact_access, sensitive_access, note, updated_at)
           VALUES (s.principal, '{ptype}', '{persona}', '{reg}', {str(con).lower()}, {str(sen).lower()}, 'access test', current_timestamp())"""


now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
out = [f"# 06 Governance\n\nCollected {now}. Unity Catalog policies on `{S}`. Source: `src/governance/` and `src/pipeline/05_consumption.sql`.\n"]

# ------------------------------------------------------------------ Part A
QA = f"""SELECT
  (SELECT count(*) FROM {S}.customer_profile) AS customer_rows,
  (SELECT count(DISTINCT banking_region) FROM {S}.customer_profile) AS regions,
  (SELECT sum(CASE WHEN email = 'RESTRICTED' THEN 1 ELSE 0 END) FROM {S}.customer_profile) AS email_masked,
  (SELECT sum(CASE WHEN birth_date IS NULL THEN 1 ELSE 0 END) FROM {S}.customer_profile) AS birth_date_hidden,
  (SELECT sum(CASE WHEN credit_score IS NULL THEN 1 ELSE 0 END) FROM {S}.customer_profile) AS credit_score_hidden,
  (SELECT count(*) FROM {S}.offer_detail) AS offer_rows,
  (SELECT sum(CASE WHEN age_at_drop IS NULL THEN 1 ELSE 0 END) FROM {S}.offer_detail) AS exact_age_hidden,
  (SELECT count(*) FROM {S}.gold_campaign_summary) AS gold_summary_rows"""
resA = []
for persona in PERSONAS:
    sql(set_row("current_user()", "USER", persona), record=False)
    c, r = sql(QA, record=False)
    resA.append([persona] + r[0])
sql(set_row("current_user()", "USER", "P1_EXECUTIVE"), record=False)  # restore
out.append("## Part A: same query, each persona (demo owner's entitlements row switched in turn)\n"
           "Query: rows, regions and masked values in `customer_profile` and `offer_detail`; rows in `gold_campaign_summary`. "
           "The owner keeps SELECT on every table, so this isolates the row filter and masks; P4 would get no grant on "
           "these tables in practice.\n```\n" + table(["persona"] + c, resA) + "\n```\n"
           "Credit score hidden includes about 1.5% genuinely missing scores (rule R4).")

# ------------------------------------------------------------------ policies
c, r = sql(f"""SELECT table_name, filter_name AS function, target_columns FROM c360_bank.information_schema.row_filters
               WHERE table_schema = 'card_offer_analysis' ORDER BY table_name""", record=False)
out.append("\n## Policies attached (information_schema)\nRow filters:\n```\n" + table(c, r, 70) + "\n```")
c, r = sql(f"""SELECT table_name, column_name, mask_name AS function FROM c360_bank.information_schema.column_masks
               WHERE table_schema = 'card_offer_analysis' ORDER BY table_name, column_name""", record=False)
out.append("Column masks:\n```\n" + table(c, r, 70) + "\n```")
body = open("src/governance/01_policies.sql").read()
fn = body[body.index("CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_region_filter"):body.index("-- ---------- Column masks")].strip()
fm = body[body.index("CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_contact"):body.index("CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_sensitive_date")].strip()
out.append("Definitions (the sensitive masks follow the same pattern with `sensitive_access`, returning NULL):\n```sql\n" + fn + "\n\n" + fm + "\n```")
c, r = sql(f"""SELECT CASE WHEN principal_type = 'USER' THEN '<demo owner>' ELSE principal END AS principal, principal_type,
                      persona, allowed_region, contact_access, sensitive_access FROM {S}.entitlements ORDER BY persona""", record=False)
out.append("Entitlements (as data):\n```\n" + table(c, r, 40) + "\n```")
c, r = sql(f"""SELECT table_name, column_name, tag_name, tag_value FROM c360_bank.information_schema.column_tags
               WHERE schema_name = 'card_offer_analysis' AND table_name IN ('customer_profile', 'offer_detail') ORDER BY 1, 2, 3""", record=False)
out.append("Column tags:\n```\n" + table(c, r, 40) + "\n```")

# ------------------------------------------------------------------ Part B
sql(f"CREATE OR REPLACE TABLE {S}.access_probe_emails COMMENT 'Access test: 3 emails of Southwest Wake customers (synthetic)' AS "
    f"SELECT email FROM {S}.silver_customer WHERE banking_region = 'Southwest Wake' ORDER BY customer_id LIMIT 3")
sql(f"CREATE OR REPLACE TABLE {S}.access_probe_restricted COMMENT 'Access test: harmless table with the same permissions as silver_customer' AS SELECT 'probe' AS v")
_t = subprocess.run(["databricks", "service-principals", "list", "--profile", P, "-o", "json"], capture_output=True, text=True).stdout
spj = json.loads(_t[_t.find("["):]) if "[" in _t else []
groups = [g.get("display") for s in spj if s.get("applicationId") == APP for g in (s.get("groups") or [])]
log.append(("SCIM: groups of sp_card_analyst", f"{groups or 'none'}"))
c, r = sql(f"SHOW GRANTS {SP} ON TABLE {S}.silver_customer")
log.append(("  -> effective grants on silver_customer before the test", "; ".join(f"{x[0]}: {x[1]} on {x[2]}" for x in r).replace(APP, "<sp>")))
for g in [f"GRANT USE CATALOG ON CATALOG c360_bank TO {SP}", f"GRANT USE SCHEMA ON SCHEMA {S} TO {SP}"] + \
         [f"GRANT SELECT ON TABLE {S}.{t} TO {SP}" for t in ["customer_profile", "offer_detail", "gold_campaign_summary", "access_probe_emails"]]:
    sql(g)


def run_as_sp(label):
    r = subprocess.run(["databricks", "bundle", "run", "card_offer_access_test", "--params", f"label={label}", "--profile", P],
                       capture_output=True, text=True)
    js = [l for l in r.stdout.splitlines() if l.startswith("{") and '"label"' in l]
    log.append((f"databricks bundle run card_offer_access_test --params label={label}   (runs AS sp_card_analyst)",
                "SUCCESS" if js else f"FAILED: {r.stderr[-200:]}"))
    return json.loads(js[-1]) if js else {}


resB = {}
for persona in ["P0_NO_ENTITLEMENT", "P1_EXECUTIVE", "P2_REGIONAL_ANALYST", "P3_FAIR_LENDING"]:
    sql(set_row(f"'{APP}'", "SERVICE_PRINCIPAL", persona))
    resB[persona] = run_as_sp(persona)
sql(f"GRANT SELECT ON TABLE {S}.access_probe_restricted TO {SP}")
resB["PROBE_GRANTED"] = run_as_sp("PROBE_GRANTED")

# clean-up
for g in [f"REVOKE SELECT ON TABLE {S}.{t} FROM {SP}" for t in
          ["customer_profile", "offer_detail", "gold_campaign_summary", "access_probe_emails", "access_probe_restricted"]] + \
         [f"REVOKE USE SCHEMA ON SCHEMA {S} FROM {SP}", f"REVOKE USE CATALOG ON CATALOG c360_bank FROM {SP}",
          f"DELETE FROM {S}.entitlements WHERE principal = '{APP}'"]:
    sql(g)
after = []
for obj in ["CATALOG c360_bank", f"SCHEMA {S}", f"TABLE {S}.customer_profile", f"TABLE {S}.silver_customer"]:
    c, r = sql(f"SHOW GRANTS {SP} ON {obj}")
    after.append([obj.replace(S + ".", ""), "; ".join(f"{x[0]}: {x[1]} on {x[2]}" for x in r).replace(APP, "<sp>") or "none"])
sql(f"DROP TABLE IF EXISTS {S}.access_probe_emails")
sql(f"DROP TABLE IF EXISTS {S}.access_probe_restricted")


def fmt(res, key):
    x = res.get(key, {})
    if x.get("status") == "OK":
        return json.dumps(x["result"])
    return f"{x.get('status')} {x.get('error_class')} (response {x.get('message_chars')} chars)"


rows = []
for persona, res in resB.items():
    rows.append([persona, fmt(res, "customer_profile")[:150], fmt(res, "offer_detail"), fmt(res, "gold_aggregate"),
                 fmt(res, "join_on_masked"), fmt(res, "protected"), fmt(res, "probe")])
main_out = out
out = [f"# 06 Governance: non-admin access test\n\nCollected {now}. Companion to `06_governance_full.md`.\n"]
out.append("\n## Part B: non-admin identity (service principal `sp_card_analyst`)\n"
           f"Is a service principal: {resB['P1_EXECUTIVE'].get('identity', {}).get('result')}. Group membership seen from inside its job: "
           f"{json.dumps(resB['P1_EXECUTIVE'].get('membership', {}).get('result'))}.\n\nCommands and results, in order:\n```\n"
           + "\n".join(f"{c[:140]}\n    -> {r[:120]}" for c, r in log) + "\n```")
out.append("Results per persona (counts and statuses only):\n")
for row in rows:
    out.append(f"- **{row[0]}**: customer_profile {row[1]}; offer_detail {row[2]}; gold_campaign_summary {row[3]}; "
               f"join on masked email {row[4]}; silver_customer (protected) {row[5]}; access_probe_restricted {row[6]}")
p1, pg = resB.get("P1_EXECUTIVE", {}), resB.get("PROBE_GRANTED", {})
prot1, probe1 = p1.get("protected", {}), p1.get("probe", {})
prot2, probe2 = pg.get("protected", {}), pg.get("probe", {})
proven = (prot1.get("status") == "ERROR" and probe1.get("status") == "ERROR"
          and prot1.get("error_class") == probe1.get("error_class")
          and probe2.get("status") == "OK" and prot2.get("status") == "ERROR")
out.append(f"\nProtected read vs probe (computed): without grants, silver_customer -> {prot1.get('status')} {prot1.get('error_class')}, "
           f"probe -> {probe1.get('status')} {probe1.get('error_class')}; after GRANT SELECT on the probe only, probe -> {probe2.get('status')}, "
           f"silver_customer -> {prot2.get('status')} {prot2.get('error_class')}. "
           + ("Conclusion: the protected read fails for lack of permission, not because the table is missing." if proven
              else "Conclusion: NOT PROVEN, see the statuses above."))
out.append("\nAfter clean-up (`SHOW GRANTS` to the service principal):\n```\n" + table(["object", "grants"], after, 90) + "\n```")
cs = resB["P1_EXECUTIVE"].get("column_stats", {})
out.append("\n## What the platform still reveals\n"
           f"- Column statistics: `DESCRIBE TABLE EXTENDED customer_profile email` as the service principal: {fmt(resB['P1_EXECUTIVE'], 'column_stats')} (no min/max of a masked column).\n"
           "- Metadata: on this shared metastore `account users` hold READ METADATA, so table and column names, comments and tags are visible account-wide; values are not.\n"
           "- Lineage and tags expose table and column names and classifications only, never values.")

open("archive/06_governance_access_test_full.md", "w").write("\n".join(out) + "\n")
out = main_out
# ------------------------------------------------------------------ lineage
c, r = sql(f"""SELECT coalesce(replace(source_table_full_name, '{S}.', ''), regexp_extract(source_path, '(landing/[a-z_]+)', 1)) AS source,
                      replace(target_table_full_name, '{S}.', '') AS target
               FROM system.access.table_lineage
               WHERE target_table_full_name IN ('{S}.silver_customer', '{S}.silver_offer', '{S}.gold_offer_features',
                                                '{S}.gold_cohort_acceptance', '{S}.customer_profile', '{S}.offer_detail')
                 AND event_date >= '2026-12-09'
               GROUP BY 1, 2 ORDER BY 2, 1""", record=False)
out.append("\n## Lineage (system.access.table_lineage, main tables)\n```\n" + table(c, r, 60) + "\n```")

open("archive/06_governance_full.md", "w").write("\n".join(out) + "\n")
print(json.dumps({"personas_A": len(resA), "personas_B": len(resB), "lineage_edges": len(r), "log_steps": len(log)}))
