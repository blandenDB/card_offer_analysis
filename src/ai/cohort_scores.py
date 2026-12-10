"""Roll the next-campaign customer scores up to cohorts (geography x income band x credit
tier x offer): eligible customers, expected acceptance (mean score), whether it clears the
5% threshold, rank, a reportable flag (D27: at least 200 eligible customers, not Unknown geography) with its own rank, and the 3 components that lift the cohort most (mean points).
Reads ml_offer_scores; writes ml_cohort_scores. Prints a JSON summary."""

import argparse
import json

from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
MIN_ELIGIBLE = 200  # D27: minimum eligible customers for a reportable cohort; Unknown geography excluded

spark.sql(f"""
CREATE OR REPLACE TABLE {S}.ml_cohort_scores
COMMENT 'Next-campaign cohorts (geography x income band x credit tier x offer): expected acceptance from the propensity model, rank and top drivers'
AS WITH base AS (
  SELECT campaign_cd, offer_variant, geo_type, income_band, credit_tier, model_version,
         count(*) AS eligible_customers, avg(score) AS expected_rate
  FROM {S}.ml_offer_scores GROUP BY ALL
), comp AS (
  SELECT campaign_cd, offer_variant, geo_type, income_band, credit_tier, c.key AS component, avg(c.value) AS mean_contribution
  FROM {S}.ml_offer_scores LATERAL VIEW explode(from_json(to_json(components), 'map<string,double>')) c AS key, value
  GROUP BY ALL
), top3 AS (
  SELECT campaign_cd, offer_variant, geo_type, income_band, credit_tier,
         collect_list(concat(
           CASE component WHEN 'geo_type' THEN concat('geo_type=', geo_type) WHEN 'income_band' THEN concat('income_band=', income_band)
                          WHEN 'credit_tier' THEN concat('credit_tier=', credit_tier) WHEN 'campaign_quarter' THEN 'campaign_quarter=4'
                          ELSE component END,
           ' (+', CAST(round(100 * mean_contribution) AS INT), ' pts)')) AS top_drivers
  FROM (SELECT *, row_number() OVER (PARTITION BY campaign_cd, offer_variant, geo_type, income_band, credit_tier
                                     ORDER BY mean_contribution DESC) AS rn FROM comp)
  WHERE rn <= 3 AND mean_contribution > 0
  GROUP BY ALL
)
SELECT *, CASE WHEN reportable THEN row_number() OVER (PARTITION BY reportable ORDER BY expected_rate DESC) END AS reportable_rank
FROM (
  SELECT b.*, coalesce(t.top_drivers, array()) AS top_drivers, b.expected_rate >= 0.05 AS above_threshold,
         row_number() OVER (ORDER BY b.expected_rate DESC) AS rank,
         -- shown, explained and proposed only if large enough to act on and check afterwards (D27)
         b.eligible_customers >= {MIN_ELIGIBLE} AND b.geo_type <> 'Unknown' AS reportable
  FROM base b LEFT JOIN top3 t USING (campaign_cd, offer_variant, geo_type, income_band, credit_tier)
)
""")
r = spark.sql(f"""SELECT count(*) AS n, sum(CASE WHEN above_threshold THEN 1 ELSE 0 END) AS above,
  sum(CASE WHEN reportable THEN 1 ELSE 0 END) AS reportable, sum(CASE WHEN reportable AND above_threshold THEN 1 ELSE 0 END) AS reportable_above
  FROM {S}.ml_cohort_scores""").collect()[0]
print(json.dumps({"cohorts_scored": r["n"], "cohorts_above_5pct": r["above"], "reportable": r["reportable"], "reportable_above_5pct": r["reportable_above"], "min_eligible": MIN_ELIGIBLE}))
