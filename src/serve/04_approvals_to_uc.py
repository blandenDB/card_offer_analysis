"""Close the loop: read the APPROVED target profiles from Lakebase back into Unity Catalog and build
the next campaign's customer target list for campaign operations.

- target_profile_approved: the current approved profiles (the history stays in Lakebase).
- next_campaign_target_list: customers in approved cohorts, one offer per customer (the higher
  score), opted-out customers excluded, top 20,000 by model score. Governed in Unity Catalog:
  a row filter (never an opted-out customer; caller's regions) and contact masks, re-applied on
  every run. Campaign operations (P4) is granted only this table and the outbound volume.
- outbound/<campaign>/target_list.csv: the file for the vendor (same rows).
Rerun-safe (recomputed from the current approvals). Prints a JSON summary."""

import argparse
import json
import os

import psycopg
from databricks.sdk import WorkspaceClient
from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--project", required=True)
ap.add_argument("--campaign_size", type=int, default=20000)
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
EP = f"projects/{a.project}/branches/production/endpoints/primary"
w = WorkspaceClient()
spark = SparkSession.builder.getOrCreate()

ep = w.postgres.get_endpoint(name=EP)
cred = w.postgres.generate_database_credential(endpoint=EP)
with psycopg.connect(host=ep.status.hosts.host, dbname="card_offer", user=w.current_user.me().user_name,
                     password=cred.token, sslmode="require") as conn, conn.cursor() as cur:
    cur.execute("""SELECT profile_key, campaign_cd, owner, notes, decided_at, updated_by FROM app.target_profile
                   WHERE status = 'APPROVED' ORDER BY profile_key""")
    approved = cur.fetchall()
rows = []
for key, camp, owner, notes, decided, by in approved:
    _, ov, geo, inc, cr = key.split("|")
    rows.append((key, camp, ov, geo, inc, cr, owner, notes, decided, by))
schema = ("profile_key STRING, campaign_cd STRING, offer_variant STRING, geo_type STRING, income_band STRING, credit_tier STRING, "
          "owner STRING, notes STRING, decided_at TIMESTAMP, approved_by STRING")
spark.createDataFrame(rows, schema).createOrReplaceTempView("v_approved")
spark.sql(f"""CREATE OR REPLACE TABLE {S}.target_profile_approved
COMMENT 'Target profiles approved in the app (read back from Lakebase app.target_profile; history stays in Lakebase)'
AS SELECT *, current_timestamp() AS synced_at FROM v_approved""")

src = spark.sql(f"""
  SELECT s.campaign_cd, s.customer_id, s.offer_variant,
         CASE s.offer_variant WHEN 'GAS_GROCERIES' THEN 'GOLD_GAS_GROC' ELSE 'GOLD_TRVL_DINE' END AS offer_cd,
         s.score, array_join(s.top_drivers, '; ') AS top_drivers, a.profile_key,
         c.first_name, c.last_name, c.email, c.address_line_1, c.city, c.postal_cd, c.banking_region, c.marketing_opt_out
  FROM {S}.ml_offer_scores s
  JOIN {S}.target_profile_approved a
    ON a.campaign_cd = s.campaign_cd AND a.offer_variant = s.offer_variant AND a.geo_type = s.geo_type
   AND a.income_band = s.income_band AND a.credit_tier = s.credit_tier
  JOIN {S}.silver_customer c ON c.customer_id = s.customer_id
  WHERE NOT c.marketing_opt_out
  QUALIFY row_number() OVER (PARTITION BY s.customer_id ORDER BY s.score DESC) = 1
  ORDER BY s.score DESC
  LIMIT {a.campaign_size}""")
src.createOrReplaceTempView("v_targets")
spark.sql(f"""CREATE OR REPLACE TABLE {S}.next_campaign_target_list
COMMENT 'Next campaign target list for campaign operations: approved cohorts only, one offer per customer, top by model score, opted-out customers never included. Governed: row filter and contact masks.'
AS SELECT *, row_number() OVER (ORDER BY score DESC) AS send_rank, current_timestamp() AS built_at FROM v_targets""")
for stmt in [
    f"ALTER TABLE {S}.next_campaign_target_list SET ROW FILTER {S}.f_target_list_filter ON (marketing_opt_out, banking_region)",
    *[f"ALTER TABLE {S}.next_campaign_target_list ALTER COLUMN {c} SET MASK {S}.f_mask_contact" for c in ["first_name", "last_name", "email", "address_line_1"]],
    f"ALTER TABLE {S}.next_campaign_target_list SET TAGS ('arkterus_layer' = 'consumption', 'arkterus_contains_pii' = 'true')",
    f"ALTER TABLE {S}.next_campaign_target_list ALTER COLUMN email SET TAGS ('class.email_address' = '', 'arkterus_pii' = 'contact')",
    f"ALTER TABLE {S}.next_campaign_target_list ALTER COLUMN address_line_1 SET TAGS ('class.street_address' = '', 'arkterus_pii' = 'contact')",
]:
    spark.sql(stmt)

stats = spark.sql("""SELECT count(*) AS n, sum(CASE WHEN marketing_opt_out THEN 1 ELSE 0 END) AS opted_out,
                            count(DISTINCT customer_id) AS customers, count(DISTINCT profile_key) AS profiles FROM v_targets""").collect()[0]
camp = rows[0][1] if rows else "none"
out_dir = f"/Volumes/{a.catalog}/{a.schema}/outbound/{camp}"
os.makedirs(out_dir, exist_ok=True)
pdf = src.select("send_rank" if False else "customer_id", "offer_cd", "first_name", "last_name", "address_line_1", "city", "postal_cd", "email").toPandas()
pdf.to_csv(f"{out_dir}/target_list.csv", index=False)
print(json.dumps({"approved_profiles": len(rows), "target_rows": stats["n"], "distinct_customers": stats["customers"],
                  "opted_out_in_list": stats["opted_out"], "profiles_in_list": stats["profiles"],
                  "outbound_file": f"outbound/{camp}/target_list.csv", "outbound_rows": len(pdf)}))
