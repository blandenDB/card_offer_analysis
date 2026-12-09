-- =====================================================================================
-- CONSUMPTION: the governed tables people and Genie query. Row filter and column masks
-- are attached in the definition (functions from src/governance/01_policies.sql).
-- Nothing in the pipeline or the ML job reads these tables, so policies never change
-- what is computed. Aggregate gold tables carry no customer rows and need no filter.
-- =====================================================================================

CREATE OR REFRESH MATERIALIZED VIEW customer_profile (
  customer_id         BIGINT        COMMENT 'Customer number (surviving ECIF party after duplicate parties are merged)',
  first_name          STRING        COMMENT 'First name (contact field)' MASK c360_bank.card_offer_analysis.f_mask_contact,
  last_name           STRING        COMMENT 'Last name (contact field)' MASK c360_bank.card_offer_analysis.f_mask_contact,
  email               STRING        COMMENT 'Email address (contact field)' MASK c360_bank.card_offer_analysis.f_mask_contact,
  address_line_1      STRING        COMMENT 'Street address (contact field)' MASK c360_bank.card_offer_analysis.f_mask_contact,
  city                STRING        COMMENT 'City (standardised spelling)',
  postal_cd           STRING        COMMENT '5-digit ZIP code',
  geo_type            STRING        COMMENT 'Urban, Suburban, Exurban, Small City or Rural (from the ZIP); Unknown if the ZIP is not in the reference',
  banking_region      STRING        COMMENT 'Banking region (from the ZIP); rows are filtered to the regions you are entitled to',
  home_branch         STRING        COMMENT 'Home branch number',
  birth_date          DATE          COMMENT 'Date of birth (fair-lending protected; reporting only)' MASK c360_bank.card_offer_analysis.f_mask_sensitive_date,
  age_group           STRING        COMMENT 'Age group today (fair-lending protected; reporting only, never used for targeting)',
  household_income    DECIMAL(12,2) COMMENT 'Stated annual household income (financial, sensitive)' MASK c360_bank.card_offer_analysis.f_mask_sensitive_decimal,
  income_band         STRING        COMMENT 'Lower Income (<$50K), Middle Income ($50K-$100K), Upper Middle Income ($100K-$200K), Affluent ($200K+)',
  credit_score        INT           COMMENT 'Latest credit score (financial, sensitive)' MASK c360_bank.card_offer_analysis.f_mask_sensitive_int,
  credit_tier         STRING        COMMENT 'Super Prime (740+), Prime (680-739), Near Prime (620-679), Subprime (<620)',
  marketing_opt_out   BOOLEAN       COMMENT 'Customer opted out of marketing (never targeted)',
  customer_since      DATE          COMMENT 'Customer since',
  had_duplicate_party BOOLEAN       COMMENT 'True if two ECIF parties were merged into this customer'
)
COMMENT 'One row per Arkterus Bank customer. Governed: rows filtered by banking region; contact and sensitive fields masked by entitlement.'
WITH ROW FILTER c360_bank.card_offer_analysis.f_region_filter ON (banking_region)
AS SELECT
  customer_id, first_name, last_name, email, address_line_1, city, postal_cd,
  coalesce(geo_type, 'Unknown') AS geo_type, coalesce(banking_region, 'Unknown') AS banking_region, home_branch,
  birth_date,
  CASE WHEN months_between(current_date(), birth_date) / 12 < 30 THEN '18-29'
       WHEN months_between(current_date(), birth_date) / 12 < 45 THEN '30-44'
       WHEN months_between(current_date(), birth_date) / 12 < 60 THEN '45-59'
       WHEN months_between(current_date(), birth_date) / 12 < 75 THEN '60-74' ELSE '75+' END AS age_group,
  household_income,
  CASE WHEN household_income IS NULL THEN NULL WHEN household_income < 50000 THEN 'Lower Income'
       WHEN household_income < 100000 THEN 'Middle Income' WHEN household_income < 200000 THEN 'Upper Middle Income'
       ELSE 'Affluent' END AS income_band,
  credit_score,
  CASE WHEN credit_score IS NULL THEN NULL WHEN credit_score >= 740 THEN 'Super Prime' WHEN credit_score >= 680 THEN 'Prime'
       WHEN credit_score >= 620 THEN 'Near Prime' ELSE 'Subprime' END AS credit_tier,
  marketing_opt_out, customer_since, had_duplicate_party
FROM silver_customer;

CREATE OR REFRESH MATERIALIZED VIEW offer_detail (
  offer_id                STRING  COMMENT 'Offer identifier from the campaign tool',
  campaign_cd             STRING  COMMENT 'Campaign code, e.g. GLD-2026Q1',
  campaign_qtr            STRING  COMMENT 'Campaign quarter, e.g. 2026Q1',
  campaign_year           INT     COMMENT 'Campaign year',
  campaign_quarter        INT     COMMENT 'Quarter of the year (1-4)',
  offer_variant           STRING  COMMENT 'GAS_GROCERIES (3% cashback on gas and groceries) or TRAVEL_DINING (5x points on travel and dining)',
  channel                 STRING  COMMENT 'MAIL, EMAIL or MOBILE',
  drop_date               DATE    COMMENT 'Date the offer was sent',
  customer_id             BIGINT  COMMENT 'Customer number',
  geo_type                STRING  COMMENT 'Urban, Suburban, Exurban, Small City, Rural or Unknown',
  banking_region          STRING  COMMENT 'Banking region; rows are filtered to the regions you are entitled to',
  city                    STRING  COMMENT 'City',
  home_branch             STRING  COMMENT 'Home branch number',
  income_band             STRING  COMMENT 'Income band at selection: LT50K, 50K_100K, 100K_200K, 200K_PLUS',
  credit_tier             STRING  COMMENT 'Credit tier at selection: SP Super Prime, PR Prime, NP Near Prime',
  age_group               STRING  COMMENT 'Age group at the offer date (fair-lending protected; reporting only)',
  age_at_drop             INT     COMMENT 'Exact age at the offer date (fair-lending protected)' MASK c360_bank.card_offer_analysis.f_mask_sensitive_int,
  tenure_years            DOUBLE  COMMENT 'Years as a customer at the campaign start',
  checking_net_flow_ratio DOUBLE  COMMENT 'Checking net flow / checking credits in the quarter before the campaign (negative = spending more than comes in)',
  savings_change_3q       DOUBLE  COMMENT 'Change in savings balances over the 3 quarters before the campaign (negative = drawdown)',
  nsf_count_4q            BIGINT  COMMENT 'Insufficient-funds events in the 4 quarters before the campaign',
  digital_active          BOOLEAN COMMENT 'Used digital banking in the quarter before the campaign',
  prior_offers            BIGINT  COMMENT 'Gold offers received in earlier campaigns',
  grocery_index_yoy_pct   DOUBLE  COMMENT 'Public grocery price change, year on year, known 2 months before the campaign',
  accepted                INT     COMMENT '1 if the customer accepted the Gold offer',
  applied_not_approved    INT     COMMENT '1 if the customer applied but was not approved'
)
COMMENT 'One row per Gold card offer with the customer cohort, cash-flow signals and outcome. Governed: rows filtered by banking region; exact age masked.'
WITH ROW FILTER c360_bank.card_offer_analysis.f_region_filter ON (banking_region)
AS SELECT
  offer_id, campaign_cd, campaign_qtr, CAST(campaign_year AS INT), CAST(campaign_quarter AS INT), offer_variant, channel,
  drop_date, customer_id, geo_type, banking_region, city, home_branch, income_band, credit_tier, age_group,
  CAST(age_at_drop AS INT), CAST(tenure_years AS DOUBLE), CAST(checking_net_flow_ratio AS DOUBLE),
  CAST(savings_change_3q AS DOUBLE), CAST(nsf_count_4q AS BIGINT), digital_active, CAST(prior_offers AS BIGINT),
  CAST(grocery_index_yoy_pct AS DOUBLE), CAST(accepted AS INT), CAST(applied_not_approved AS INT)
FROM gold_offer_features;
