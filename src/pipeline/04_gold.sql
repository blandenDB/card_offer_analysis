-- =====================================================================================
-- GOLD: business-ready materialized views (5, per BUILD_PLAN.md).
-- Timing rule (EVAL_PROTOCOL.md section 2) is enforced here: features for a campaign use
-- only the quarter before it; price data must be at least 2 months old. A violation fails.
-- Age is computed for reporting and the fair-lending check only; it is never a model feature.
-- =====================================================================================

CREATE OR REFRESH MATERIALIZED VIEW gold_price_context (
  CONSTRAINT price_known_before_campaign EXPECT (price_asof_month <= add_months(campaign_start, -2)) ON VIOLATION FAIL UPDATE
)
COMMENT 'Per campaign: public grocery price index (BLS food at home, South) for the 3 months ending 2 months before the campaign, its year-on-year change and change since 2021Q1'
AS WITH campaigns AS (
  SELECT DISTINCT campaign_cd, campaign_qtr, campaign_start FROM silver_offer
), base AS (
  SELECT avg(cpi_value) AS index_2021q1 FROM silver_cpi_month WHERE year = 2021 AND month <= 3
), w AS (
  SELECT c.campaign_cd, c.campaign_qtr, c.campaign_start,
    avg(CASE WHEN p.month_start BETWEEN add_months(c.campaign_start, -4) AND add_months(c.campaign_start, -2) THEN p.cpi_value END) AS grocery_index,
    avg(CASE WHEN p.month_start BETWEEN add_months(c.campaign_start, -16) AND add_months(c.campaign_start, -14) THEN p.cpi_value END) AS grocery_index_prior_year,
    count(CASE WHEN p.month_start BETWEEN add_months(c.campaign_start, -4) AND add_months(c.campaign_start, -2) THEN p.cpi_value END) AS months_used,
    max(CASE WHEN p.month_start BETWEEN add_months(c.campaign_start, -4) AND add_months(c.campaign_start, -2) AND p.cpi_value IS NOT NULL THEN p.month_start END) AS price_asof_month
  FROM campaigns c CROSS JOIN silver_cpi_month p
  GROUP BY c.campaign_cd, c.campaign_qtr, c.campaign_start
)
SELECT w.*,
  round(w.grocery_index / w.grocery_index_prior_year - 1, 4) AS grocery_index_yoy_pct,
  round(w.grocery_index / b.index_2021q1 - 1, 4)             AS grocery_index_vs_2021q1_pct
FROM w CROSS JOIN base b;

CREATE OR REFRESH MATERIALIZED VIEW gold_offer_features (
  CONSTRAINT features_before_campaign EXPECT (feature_asof_date < campaign_start) ON VIOLATION FAIL UPDATE
)
COMMENT 'One row per valid offer: point-in-time customer, deposit, digital and price features (as of the quarter before the campaign) and the accepted label'
AS WITH resp AS (
  SELECT offer_id,
         max(CASE WHEN resp_status = 'ACCEPTED' THEN 1 ELSE 0 END) AS accepted,
         max(CASE WHEN resp_status = 'APPLIED_NOT_APPROVED' THEN 1 ELSE 0 END) AS applied_not_approved
  FROM silver_response GROUP BY offer_id
), nsf4 AS (
  SELECT o.offer_id, sum(d.nsf_count) AS nsf_count_4q
  FROM silver_offer o
  JOIN silver_deposit_quarter d
    ON d.customer_id = o.customer_id
   AND d.quarter_end BETWEEN last_day(add_months(o.campaign_start, -12)) AND date_sub(o.campaign_start, 1)
  GROUP BY o.offer_id
), prior AS (
  SELECT offer_id,
         count(*) OVER (PARTITION BY customer_id ORDER BY campaign_start ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior_offers
  FROM silver_offer
)
SELECT
  o.offer_id, o.campaign_cd, o.campaign_qtr, o.campaign_start,
  year(o.campaign_start) AS campaign_year, quarter(o.campaign_start) AS campaign_quarter,
  o.offer_variant, o.channel, o.drop_date, o.customer_id,
  coalesce(c.geo_type, 'Unknown') AS geo_type, coalesce(c.banking_region, 'Unknown') AS banking_region,
  c.city, c.home_branch, o.income_band, o.credit_tier,
  -- reporting only (fair-lending check); never a model feature
  floor(months_between(o.drop_date, c.birth_date) / 12) AS age_at_drop,
  CASE WHEN months_between(o.drop_date, c.birth_date) / 12 < 30 THEN '18-29'
       WHEN months_between(o.drop_date, c.birth_date) / 12 < 45 THEN '30-44'
       WHEN months_between(o.drop_date, c.birth_date) / 12 < 60 THEN '45-59'
       WHEN months_between(o.drop_date, c.birth_date) / 12 < 75 THEN '60-74'
       ELSE '75+' END AS age_group,
  round(datediff(o.campaign_start, c.customer_since) / 365.25, 2) AS tenure_years,
  date_sub(o.campaign_start, 1) AS feature_asof_date,
  d1.checking_balance, d1.checking_credits, d1.checking_net_flow,
  CASE WHEN d1.checking_credits > 0 THEN round(d1.checking_net_flow / d1.checking_credits, 4) END AS checking_net_flow_ratio,
  d1.savings_balance, d4.savings_balance AS savings_balance_3q_earlier,
  CASE WHEN d4.savings_balance > 0 THEN round((d1.savings_balance - d4.savings_balance) / d4.savings_balance, 4) END AS savings_change_3q,
  d1.nsf_count AS nsf_count_last_q, coalesce(n.nsf_count_4q, 0) AS nsf_count_4q,
  g.customer_id IS NOT NULL AS digital_active, g.login_count, g.mobile_active, g.bill_pay_count, g.e_statement,
  coalesce(p.prior_offers, 0) AS prior_offers,
  pc.grocery_index, pc.grocery_index_yoy_pct, pc.grocery_index_vs_2021q1_pct, pc.price_asof_month,
  coalesce(r.accepted, 0) AS accepted, coalesce(r.applied_not_approved, 0) AS applied_not_approved
FROM silver_offer o
JOIN silver_customer c ON c.customer_id = o.customer_id
LEFT JOIN silver_deposit_quarter d1 ON d1.customer_id = o.customer_id AND d1.quarter_end = date_sub(o.campaign_start, 1)
LEFT JOIN silver_deposit_quarter d4 ON d4.customer_id = o.customer_id AND d4.quarter_end = last_day(add_months(o.campaign_start, -10))
LEFT JOIN nsf4 n ON n.offer_id = o.offer_id
LEFT JOIN silver_digital_quarter g ON g.customer_id = o.customer_id AND g.period_end = date_sub(o.campaign_start, 1)
LEFT JOIN prior p ON p.offer_id = o.offer_id
LEFT JOIN gold_price_context pc ON pc.campaign_cd = o.campaign_cd
LEFT JOIN resp r ON r.offer_id = o.offer_id;

CREATE OR REFRESH MATERIALIZED VIEW gold_campaign_summary
COMMENT 'Per campaign and offer variant (plus ALL): offers, accepts, acceptance rate vs the 3% breakeven and the 5% threshold'
AS SELECT
  campaign_cd, campaign_qtr, campaign_start, campaign_year, campaign_quarter,
  coalesce(offer_variant, 'ALL') AS offer_variant,
  count(*) AS offers, sum(accepted) AS accepts, sum(applied_not_approved) AS applied_not_approved,
  round(sum(accepted) / count(*), 4) AS accept_rate,
  sum(accepted) / count(*) >= 0.03 AS at_or_above_breakeven,
  sum(accepted) / count(*) >= 0.05 AS above_threshold
FROM gold_offer_features
GROUP BY GROUPING SETS (
  (campaign_cd, campaign_qtr, campaign_start, campaign_year, campaign_quarter, offer_variant),
  (campaign_cd, campaign_qtr, campaign_start, campaign_year, campaign_quarter));

CREATE OR REFRESH MATERIALIZED VIEW gold_cohort_acceptance
COMMENT 'Per campaign, offer variant and cohort (geography type x income band x credit tier): offers, accepts, rate and whether it clears the 5% threshold'
AS SELECT
  campaign_cd, campaign_qtr, campaign_year, campaign_quarter, offer_variant,
  geo_type, income_band, credit_tier,
  CASE income_band WHEN 'LT50K' THEN 'Lower Income' WHEN '50K_100K' THEN 'Middle Income'
                   WHEN '100K_200K' THEN 'Upper Middle Income' WHEN '200K_PLUS' THEN 'Affluent' END AS income_label,
  CASE credit_tier WHEN 'SP' THEN 'Super Prime' WHEN 'PR' THEN 'Prime' WHEN 'NP' THEN 'Near Prime' ELSE 'Subprime' END AS credit_label,
  concat(geo_type, ' / ',
         CASE income_band WHEN 'LT50K' THEN 'Lower Income' WHEN '50K_100K' THEN 'Middle Income'
                          WHEN '100K_200K' THEN 'Upper Middle Income' WHEN '200K_PLUS' THEN 'Affluent' END, ' / ',
         CASE credit_tier WHEN 'SP' THEN 'Super Prime' WHEN 'PR' THEN 'Prime' WHEN 'NP' THEN 'Near Prime' ELSE 'Subprime' END) AS cohort_label,
  count(*) AS offers, sum(accepted) AS accepts,
  round(sum(accepted) / count(*), 4) AS accept_rate,
  sum(accepted) / count(*) >= 0.05 AS above_threshold
FROM gold_offer_features
GROUP BY campaign_cd, campaign_qtr, campaign_year, campaign_quarter, offer_variant, geo_type, income_band, credit_tier;

CREATE OR REFRESH MATERIALIZED VIEW gold_vendor_vs_bank
COMMENT 'Vendor one-dimensional report vs the same cut computed from bank data; income is not comparable (different bands)'
AS WITH f AS (SELECT * FROM gold_offer_features), bank AS (
  SELECT campaign_cd, 'Total' AS dimension, 'All' AS segment, count(*) AS offers, sum(accepted) AS accepts FROM f GROUP BY campaign_cd
  UNION ALL
  SELECT campaign_cd, 'Geo Type',
         CASE WHEN geo_type = 'Urban' THEN 'Urban Core' WHEN geo_type IN ('Suburban', 'Exurban') THEN 'Suburb/Exurb'
              WHEN geo_type IN ('Small City', 'Rural') THEN 'Small Town/Rural' ELSE 'Unknown' END,
         count(*), sum(accepted) FROM f GROUP BY 1, 2, 3
  UNION ALL
  SELECT campaign_cd, 'Credit Profile', CASE credit_tier WHEN 'SP' THEN 'Excellent' WHEN 'PR' THEN 'Good' ELSE 'Fair' END,
         count(*), sum(accepted) FROM f GROUP BY 1, 2, 3
  UNION ALL
  SELECT campaign_cd, 'Age', CASE WHEN age_at_drop < 35 THEN '18-34' WHEN age_at_drop < 55 THEN '35-54' ELSE '55+' END,
         count(*), sum(accepted) FROM f GROUP BY 1, 2, 3
  UNION ALL
  SELECT campaign_cd, 'Offer', CASE offer_variant WHEN 'GAS_GROCERIES' THEN 'Gas & Grocery' ELSE 'Travel & Dining' END,
         count(*), sum(accepted) FROM f GROUP BY 1, 2, 3
)
SELECT
  v.campaign_cd, v.dimension, v.segment,
  v.offers_sent AS vendor_offers, v.accepts AS vendor_accepts, v.accept_rate_pct AS vendor_rate_pct,
  b.offers AS bank_offers, b.accepts AS bank_accepts, round(100.0 * b.accepts / b.offers, 2) AS bank_rate_pct,
  round(v.accept_rate_pct - 100.0 * b.accepts / b.offers, 2) AS rate_gap_pts,
  v.dimension <> 'Household Income' AS comparable,
  CASE WHEN v.dimension = 'Household Income'
       THEN 'Vendor income bands ($75K and $150K cut-offs) do not match bank bands ($50K, $100K, $200K)' END AS note
FROM silver_vendor_cohort v
LEFT JOIN bank b ON b.campaign_cd = v.campaign_cd AND b.dimension = v.dimension AND b.segment = v.segment;

CREATE OR REFRESH MATERIALIZED VIEW gold_scoring_features (
  CONSTRAINT scoring_features_before_campaign EXPECT (feature_asof_date < campaign_start) ON VIOLATION FAIL UPDATE
)
COMMENT 'One row per customer eligible for the NEXT campaign (the quarter after the latest balance snapshot): the same point-in-time features as gold_offer_features. Eligible: customer before the campaign, credit score 660+, not opted out, no Gold card yet.'
AS WITH nxt AS (
  SELECT max(quarter_end) AS feature_asof_date, date_add(max(quarter_end), 1) AS campaign_start FROM silver_deposit_quarter
), price AS (
  SELECT
    avg(CASE WHEN p.month_start BETWEEN add_months(n.campaign_start, -4) AND add_months(n.campaign_start, -2) THEN p.cpi_value END)
      / avg(CASE WHEN p.month_start BETWEEN add_months(n.campaign_start, -16) AND add_months(n.campaign_start, -14) THEN p.cpi_value END) - 1
      AS grocery_index_yoy_pct
  FROM silver_cpi_month p CROSS JOIN nxt n
), has_gold AS (
  SELECT DISTINCT o.customer_id FROM silver_offer o JOIN silver_response r ON r.offer_id = o.offer_id WHERE r.resp_status = 'ACCEPTED'
), prior AS (
  SELECT customer_id, count(*) AS prior_offers FROM silver_offer GROUP BY customer_id
), nsf4 AS (
  SELECT d.customer_id, sum(d.nsf_count) AS nsf_count_4q
  FROM silver_deposit_quarter d CROSS JOIN nxt n
  WHERE d.quarter_end BETWEEN last_day(add_months(n.campaign_start, -12)) AND n.feature_asof_date
  GROUP BY d.customer_id
)
SELECT
  concat('GLD-', year(n.campaign_start), 'Q', quarter(n.campaign_start)) AS campaign_cd,
  n.campaign_start, year(n.campaign_start) AS campaign_year, quarter(n.campaign_start) AS campaign_quarter,
  c.customer_id, coalesce(c.geo_type, 'Unknown') AS geo_type, coalesce(c.banking_region, 'Unknown') AS banking_region,
  c.city, c.home_branch,
  CASE WHEN c.household_income < 50000 THEN 'LT50K' WHEN c.household_income < 100000 THEN '50K_100K'
       WHEN c.household_income < 200000 THEN '100K_200K' WHEN c.household_income IS NOT NULL THEN '200K_PLUS' END AS income_band,
  CASE WHEN c.credit_score >= 740 THEN 'SP' WHEN c.credit_score >= 680 THEN 'PR' WHEN c.credit_score >= 620 THEN 'NP' ELSE 'SUB' END AS credit_tier,
  CASE WHEN months_between(n.campaign_start, c.birth_date) / 12 < 30 THEN '18-29'
       WHEN months_between(n.campaign_start, c.birth_date) / 12 < 45 THEN '30-44'
       WHEN months_between(n.campaign_start, c.birth_date) / 12 < 60 THEN '45-59'
       WHEN months_between(n.campaign_start, c.birth_date) / 12 < 75 THEN '60-74' ELSE '75+' END AS age_group,
  round(datediff(n.campaign_start, c.customer_since) / 365.25, 2) AS tenure_years,
  n.feature_asof_date,
  d1.checking_balance, d1.checking_credits, d1.checking_net_flow,
  CASE WHEN d1.checking_credits > 0 THEN round(d1.checking_net_flow / d1.checking_credits, 4) END AS checking_net_flow_ratio,
  d1.savings_balance, d4.savings_balance AS savings_balance_3q_earlier,
  CASE WHEN d4.savings_balance > 0 THEN round((d1.savings_balance - d4.savings_balance) / d4.savings_balance, 4) END AS savings_change_3q,
  d1.nsf_count AS nsf_count_last_q, coalesce(f.nsf_count_4q, 0) AS nsf_count_4q,
  g.customer_id IS NOT NULL AS digital_active, g.login_count, g.mobile_active,
  coalesce(pr.prior_offers, 0) AS prior_offers,
  round(px.grocery_index_yoy_pct, 4) AS grocery_index_yoy_pct
FROM silver_customer c
CROSS JOIN nxt n
CROSS JOIN price px
LEFT JOIN silver_deposit_quarter d1 ON d1.customer_id = c.customer_id AND d1.quarter_end = n.feature_asof_date
LEFT JOIN silver_deposit_quarter d4 ON d4.customer_id = c.customer_id AND d4.quarter_end = last_day(add_months(n.campaign_start, -10))
LEFT JOIN nsf4 f ON f.customer_id = c.customer_id
LEFT JOIN silver_digital_quarter g ON g.customer_id = c.customer_id AND g.period_end = n.feature_asof_date
LEFT JOIN prior pr ON pr.customer_id = c.customer_id
LEFT ANTI JOIN has_gold hg ON hg.customer_id = c.customer_id
WHERE c.customer_since < n.campaign_start AND c.credit_score >= 660 AND NOT c.marketing_opt_out;
