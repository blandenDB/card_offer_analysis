"""GOVERNANCE 3 of 3: minimum grants, generated from the entitlements table, so an access
change is a row change. Rerun-safe (GRANT is idempotent). Prints a JSON summary.

P1, P2, P3 read the governed customer-level tables and the aggregate gold tables.
P4 reads only the approved target list (next_campaign_target_list).
WORKSPACE_GROUP rows get no grants: Unity Catalog grants need account-level groups.
The identity running this job owns the objects and needs no grant.
"""

import argparse
import json

from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
a = ap.parse_args()
spark = SparkSession.builder.getOrCreate()
S = f"{a.catalog}.{a.schema}"

PERSONA_TABLES = {
    "P1_EXECUTIVE": ["customer_profile", "offer_detail", "gold_campaign_summary", "gold_cohort_acceptance",
                     "gold_vendor_vs_bank", "gold_price_context"],
    "P2_REGIONAL_ANALYST": ["customer_profile", "offer_detail", "gold_campaign_summary", "gold_cohort_acceptance",
                            "gold_vendor_vs_bank", "gold_price_context"],
    "P3_FAIR_LENDING": ["customer_profile", "offer_detail", "gold_campaign_summary", "gold_cohort_acceptance",
                        "gold_vendor_vs_bank", "gold_price_context"],
    "P4_CAMPAIGN_OPS": ["next_campaign_target_list"],
}

rows = spark.sql(f"""SELECT principal, principal_type, persona FROM {S}.entitlements
                     WHERE principal_type IN ('USER', 'SERVICE_PRINCIPAL', 'ACCOUNT_GROUP')
                       AND principal <> current_user()""").collect()
granted = []
for r in rows:
    tables = PERSONA_TABLES.get(r["persona"], [])
    if not tables:
        continue
    p = r["principal"].replace("`", "")
    tables = [t for t in tables if spark.catalog.tableExists(f"{S}.{t}")]
    spark.sql(f"GRANT USE CATALOG ON CATALOG {a.catalog} TO `{p}`")
    spark.sql(f"GRANT USE SCHEMA ON SCHEMA {S} TO `{p}`")
    for t in tables:
        spark.sql(f"GRANT SELECT ON TABLE {S}.{t} TO `{p}`")
    spark.sql(f"GRANT EXECUTE ON FUNCTION {S}.f_my_persona TO `{p}`")
    if r["persona"] == "P4_CAMPAIGN_OPS" and spark.catalog.tableExists(f"{S}.next_campaign_target_list"):
        spark.sql(f"GRANT READ VOLUME ON VOLUME {S}.outbound TO `{p}`")
    granted.append({"principal_type": r["principal_type"], "persona": r["persona"], "tables": len(tables)})

skipped = spark.sql(f"SELECT count(*) AS n FROM {S}.entitlements WHERE principal_type = 'WORKSPACE_GROUP'").collect()[0]["n"]
print(json.dumps({"principals_granted": len(granted), "grants": granted, "workspace_groups_policy_only": int(skipped)}))
