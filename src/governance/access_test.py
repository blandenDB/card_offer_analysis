"""Access test, run AS the non-admin service principal sp_card_analyst (job run_as).

Every check prints only counts, statuses, error classes and message sizes: never row
content, never the text of an error (which could echo data). The last line of output is
one JSON summary that tools/run_governance_test.py reads back.
"""

import argparse
import json
import re

from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--label", default="check")
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()


def attempt(name, sql, shape):
    try:
        rows = spark.sql(sql).collect()
        return {"check": name, "status": "OK", "result": shape(rows)}
    except Exception as e:  # record the class and size of the response only
        msg = str(e)
        m = re.search(r"\[([A-Z_][A-Z0-9_.]+)\]", msg)
        return {"check": name, "status": "ERROR", "error_class": m.group(1) if m else type(e).__name__,
                "message_chars": len(msg)}


out = {"label": a.label}
out["identity"] = attempt("identity", "SELECT current_user() AS u", lambda r: {"is_service_principal": "@" not in r[0]["u"]})
out["membership"] = attempt(
    "group_membership",
    "SELECT " + ", ".join(f"is_member('{g}') AS {g}" for g in
                          ["admins", "arkterus_exec", "arkterus_regional_analyst", "arkterus_fair_lending", "arkterus_campaign_ops"]),
    lambda r: r[0].asDict())
out["customer_profile"] = attempt(
    "read customer_profile (governed)",
    f"""SELECT banking_region, count(*) AS n,
               sum(CASE WHEN email = 'RESTRICTED' THEN 1 ELSE 0 END) AS email_masked,
               sum(CASE WHEN birth_date IS NULL THEN 1 ELSE 0 END) AS birth_date_null,
               sum(CASE WHEN household_income IS NULL THEN 1 ELSE 0 END) AS income_null,
               sum(CASE WHEN credit_score IS NULL THEN 1 ELSE 0 END) AS credit_score_null
        FROM {S}.customer_profile GROUP BY banking_region ORDER BY banking_region""",
    lambda r: {"rows": sum(x["n"] for x in r), "regions": {x["banking_region"]: x["n"] for x in r},
               "email_masked": sum(x["email_masked"] for x in r), "birth_date_null": sum(x["birth_date_null"] for x in r),
               "income_null": sum(x["income_null"] for x in r), "credit_score_null": sum(x["credit_score_null"] for x in r)})
out["offer_detail"] = attempt(
    "read offer_detail (governed)",
    f"SELECT count(*) AS n, count(DISTINCT banking_region) AS regions, sum(CASE WHEN age_at_drop IS NULL THEN 1 ELSE 0 END) AS age_masked FROM {S}.offer_detail",
    lambda r: r[0].asDict())
out["gold_aggregate"] = attempt("read gold_campaign_summary (approved)", f"SELECT count(*) AS n FROM {S}.gold_campaign_summary",
                                lambda r: r[0].asDict())
out["join_on_masked"] = attempt(
    "join customer_profile.email to 3 known emails",
    f"SELECT count(*) AS matches FROM {S}.customer_profile c JOIN {S}.access_probe_emails p ON c.email = p.email",
    lambda r: r[0].asDict())
out["protected"] = attempt("read silver_customer (protected, no grant)", f"SELECT count(*) AS n FROM {S}.silver_customer",
                           lambda r: r[0].asDict())
out["probe"] = attempt("read access_probe_restricted (harmless, same permissions as protected)",
                       f"SELECT count(*) AS n FROM {S}.access_probe_restricted", lambda r: r[0].asDict())
out["column_stats"] = attempt(
    "column statistics on masked email",
    f"DESCRIBE TABLE EXTENDED {S}.customer_profile email",
    lambda r: {"min_or_max_shown": any(x[0] in ("min", "max") and x[1] not in (None, "NULL", "") for x in r)})

print(json.dumps(out, default=str))
