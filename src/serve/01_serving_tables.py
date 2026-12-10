"""Build the cohort-level Delta tables that are synced to Lakebase (read-only in Postgres).
No customer rows and no personal data: Unity Catalog row filters and masks do not follow
data into Postgres, so only aggregates leave Unity Catalog. Rerun-safe (CREATE OR REPLACE).
Prints a JSON summary."""

import argparse
import json

from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
LABEL = """concat(geo_type, ' / ',
  CASE income_band WHEN 'LT50K' THEN 'Lower Income' WHEN '50K_100K' THEN 'Middle Income'
                   WHEN '100K_200K' THEN 'Upper Middle Income' ELSE 'Affluent' END, ' / ',
  CASE credit_tier WHEN 'SP' THEN 'Super Prime' WHEN 'PR' THEN 'Prime' WHEN 'NP' THEN 'Near Prime' ELSE 'Subprime' END)"""

spark.sql(f"""CREATE OR REPLACE TABLE {S}.srv_target_profile
COMMENT 'Machine-owned side of each target profile (reportable cohort x offer for the next campaign): scores, drivers and the GenAI explanation. Synced to Lakebase.'
AS SELECT
  concat_ws('|', s.campaign_cd, s.offer_variant, s.geo_type, s.income_band, s.credit_tier) AS profile_key,
  s.campaign_cd, s.offer_variant,
  CASE s.offer_variant WHEN 'GAS_GROCERIES' THEN 'Gas and Groceries (3% cashback)' ELSE 'Travel and Dining (5x points)' END AS offer_label,
  s.geo_type, s.income_band, s.credit_tier, {LABEL.replace('geo_type', 's.geo_type').replace('income_band', 's.income_band').replace('credit_tier', 's.credit_tier')} AS cohort_label,
  s.eligible_customers, round(s.expected_rate, 6) AS expected_rate, s.above_threshold, s.reportable_rank,
  array_join(s.top_drivers, '; ') AS top_drivers, s.model_version,
  e.why AS ai_why, e.next_action AS ai_next_action, e.explanation_type AS ai_explanation_type, e.caveat AS ai_caveat,
  e.prompt_version AS ai_prompt_version, e.model AS ai_model, e.number_check_pass AS ai_number_check_pass,
  current_timestamp() AS refreshed_at
FROM {S}.ml_cohort_scores s
LEFT JOIN {S}.genai_cohort_explanations e
  USING (campaign_cd, offer_variant, geo_type, income_band, credit_tier)
WHERE s.reportable""")

spark.sql(f"""CREATE OR REPLACE TABLE {S}.srv_campaign_summary
COMMENT 'Campaign results by offer (and ALL) for the app charts. Synced to Lakebase.'
AS SELECT concat_ws('|', campaign_cd, offer_variant) AS summary_key, *, current_timestamp() AS refreshed_at
FROM {S}.gold_campaign_summary""")

spark.sql(f"""CREATE OR REPLACE TABLE {S}.srv_cohort_history
COMMENT 'Cohort acceptance per campaign (geography x income band x credit tier x offer) for the cohort explorer. Synced to Lakebase.'
AS SELECT concat_ws('|', campaign_cd, offer_variant, geo_type, income_band, credit_tier) AS history_key,
  campaign_cd, campaign_qtr, campaign_year, campaign_quarter, offer_variant, geo_type, income_band, credit_tier,
  cohort_label, offers, accepts, accept_rate, above_threshold, current_timestamp() AS refreshed_at
FROM {S}.gold_cohort_acceptance""")

spark.sql(f"""CREATE OR REPLACE TABLE {S}.srv_writeup_draft
COMMENT 'Machine-owned side of each quarterly write-up: the GenAI draft and its checks. Synced to Lakebase.'
AS SELECT campaign_cd, headline, summary, array_join(key_findings, '\\n') AS key_findings,
  to_json(cohorts_to_watch) AS cohorts_to_watch_json, array_join(next_actions, '\\n') AS next_actions,
  array_join(caveats, '\\n') AS caveats, number_check_pass, prompt_version, model, generated_at,
  current_timestamp() AS refreshed_at
FROM {S}.genai_writeup""")

counts = {t: spark.table(f"{S}.{t}").count() for t in ["srv_target_profile", "srv_campaign_summary", "srv_cohort_history", "srv_writeup_draft"]}
print(json.dumps({"serving_tables": counts}))
