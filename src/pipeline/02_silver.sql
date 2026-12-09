-- =====================================================================================
-- SILVER: cleaned and conformed. Types cast, text trimmed, codes standardised, business
-- keys deduplicated. Every DROP ROW rule has a matching quarantine_* table with a reason,
-- so nothing disappears silently. Rule numbers (R..) match DECISIONS.md D25.
-- =====================================================================================

-- ---------- Reference ----------
CREATE OR REFRESH MATERIALIZED VIEW ref_zip_region
COMMENT 'ZIP -> city, geography type, banking region, home branch'
AS SELECT DISTINCT trim(POSTAL_CD) AS postal_cd, trim(CITY_NM) AS city, trim(GEO_TYPE) AS geo_type,
          trim(BANKING_REGION) AS banking_region, trim(HOME_BR_NBR) AS home_branch
FROM bronze_ref_zip_region;

CREATE OR REFRESH MATERIALIZED VIEW ref_branch
COMMENT 'Branches'
AS SELECT DISTINCT trim(BR_NBR) AS branch_nbr, trim(BRANCH_NM) AS branch_name, trim(CITY_NM) AS city,
          trim(POSTAL_CD) AS postal_cd
FROM bronze_ref_branch;

CREATE OR REFRESH MATERIALIZED VIEW ref_offer_code
COMMENT 'Offer code (old GLD_* and renamed GOLD_* codes) -> offer variant'
AS SELECT DISTINCT trim(offer_cd) AS offer_cd, trim(offer_variant) AS offer_variant, trim(offer_name) AS offer_name,
          to_date(valid_from) AS valid_from, to_date(NULLIF(trim(valid_to), '')) AS valid_to
FROM bronze_ref_offer_code;

-- ---------- Customer master: latest version of each party (AUTO CDC, SCD type 1) ----------
CREATE TEMPORARY VIEW v_ecif_party AS
SELECT
  CAST(trim(PARTY_ID) AS BIGINT)                      AS party_id,
  trim(FIRST_NM)                                      AS first_name,
  trim(LAST_NM)                                       AS last_name,
  try_cast(BIRTH_DT AS DATE)                          AS birth_date,
  lower(trim(EMAIL_ADDR))                             AS email,
  trim(ADDR_LINE_1)                                   AS address_line_1,
  trim(CITY_NM)                                       AS city_as_sent,
  -- city spelling variants seen in the ECIF feed -> standard name
  CASE lower(trim(CITY_NM))
    WHEN 'fuquay varina' THEN 'Fuquay-Varina' WHEN 'fuquay' THEN 'Fuquay-Varina' WHEN 'fuquay-varina' THEN 'Fuquay-Varina'
    WHEN 'holly spgs' THEN 'Holly Springs' WHEN 'raliegh' THEN 'Raleigh' WHEN 'ral' THEN 'Raleigh'
    WHEN 'chapel hil' THEN 'Chapel Hill' WHEN 'wake frst' THEN 'Wake Forest' WHEN 'cary nc' THEN 'Cary'
    WHEN 'durhm' THEN 'Durham' WHEN 'willow springs' THEN 'Willow Spring'
    ELSE initcap(trim(CITY_NM)) END                   AS city,
  upper(trim(STATE_CD))                               AS state,
  substr(trim(POSTAL_CD), 1, 5)                       AS postal_cd,
  try_cast(NULLIF(trim(HH_INCOME_AMT), '') AS DECIMAL(12, 2)) AS household_income,
  try_cast(NULLIF(trim(CREDIT_SCORE), '') AS INT)     AS credit_score,
  upper(trim(MKTG_OPT_OUT_IND)) = 'Y'                 AS marketing_opt_out,
  try_cast(CUST_SINCE_DT AS DATE)                     AS customer_since,
  trim(HOME_BR_NBR)                                   AS home_branch,
  try_cast(REC_UPDT_TS AS TIMESTAMP)                  AS rec_updt_ts,
  _source_file
FROM STREAM(bronze_ecif_party);

CREATE OR REFRESH STREAMING TABLE silver_party
COMMENT 'ECIF parties, latest version per PARTY_ID (AUTO CDC, SCD type 1 on REC_UPDT_TS). Still contains duplicate parties for one person.';

CREATE FLOW silver_party_cdc AS AUTO CDC INTO silver_party
FROM STREAM(v_ecif_party)
KEYS (party_id)
SEQUENCE BY rec_updt_ts
STORED AS SCD TYPE 1;

-- R7 (dedupe): one customer per person. Survivor = earliest customer_since, then lowest PARTY_ID.
CREATE OR REFRESH MATERIALIZED VIEW silver_party_xref
COMMENT 'Every PARTY_ID -> surviving customer_id. Duplicate parties (same name, birth date, street address) share one customer_id.'
AS SELECT
  party_id,
  FIRST_VALUE(party_id) OVER (PARTITION BY person_key ORDER BY customer_since, party_id) AS customer_id,
  person_key
FROM (
  SELECT party_id, customer_since,
         concat_ws('|', upper(first_name), upper(last_name), CAST(birth_date AS STRING), upper(address_line_1)) AS person_key
  FROM silver_party
);

CREATE OR REFRESH MATERIALIZED VIEW silver_customer (
  CONSTRAINT r3_income_present     EXPECT (household_income IS NOT NULL),
  CONSTRAINT r4_credit_score_valid EXPECT (credit_score IS NOT NULL AND credit_score BETWEEN 300 AND 850),
  CONSTRAINT r5_city_in_reference  EXPECT (city_in_reference),
  CONSTRAINT r6_zip_in_reference   EXPECT (geo_type IS NOT NULL)
)
COMMENT 'One row per customer (duplicate parties merged). Holds PII (name, email, address, birth date): governed in Unity Catalog.'
AS WITH parties AS (
  SELECT x.customer_id, x.party_id, p.*  EXCEPT (party_id)
  FROM silver_party_xref x JOIN silver_party p ON p.party_id = x.party_id
), survivor AS (
  SELECT * FROM parties WHERE party_id = customer_id
), rollup AS (
  SELECT customer_id, count(*) AS party_count, min(customer_since) AS customer_since,
         bool_or(marketing_opt_out) AS marketing_opt_out
  FROM parties GROUP BY customer_id
)
SELECT
  s.customer_id, s.first_name, s.last_name, s.birth_date, s.email, s.address_line_1,
  s.city, s.city_as_sent, s.state, s.postal_cd,
  z.geo_type, z.banking_region,
  rc.city IS NOT NULL AS city_in_reference,
  s.home_branch, s.household_income, s.credit_score,
  r.marketing_opt_out, r.customer_since, r.party_count, r.party_count > 1 AS had_duplicate_party,
  s.rec_updt_ts AS last_updated_ts
FROM survivor s
JOIN rollup r USING (customer_id)
LEFT JOIN ref_zip_region z ON z.postal_cd = s.postal_cd
LEFT JOIN (SELECT DISTINCT city FROM ref_zip_region) rc ON rc.city = s.city;

-- ---------- Core deposit system ----------
CREATE TEMPORARY VIEW v_deposit_account AS
SELECT
  CAST(trim(ACCT_NBR) AS BIGINT)                  AS acct_nbr,
  trim(CIF_NBR)                                   AS cif_nbr,
  CAST(trim(CIF_NBR) AS BIGINT)                   AS cif_party_id,  -- zero-padded text -> ECIF PARTY_ID
  trim(PROD_CD)                                   AS product_code,
  try_cast(OPEN_DT AS DATE)                       AS open_date,
  try_cast(NULLIF(trim(CLOSE_DT), '') AS DATE)    AS close_date,
  trim(BR_NBR)                                    AS branch_nbr,
  trim(ACCT_STAT_CD)                              AS account_status,
  to_date(regexp_extract(_source_file, 'DEP_ACCT_([0-9]{8})', 1), 'yyyyMMdd') AS extract_date,
  _source_file
FROM STREAM(bronze_deposit_account);

CREATE OR REFRESH STREAMING TABLE silver_deposit_account_latest
COMMENT 'Deposit accounts, latest status per ACCT_NBR (AUTO CDC, SCD type 1 on extract date)';

CREATE FLOW silver_deposit_account_cdc AS AUTO CDC INTO silver_deposit_account_latest
FROM STREAM(v_deposit_account)
KEYS (acct_nbr)
SEQUENCE BY extract_date
STORED AS SCD TYPE 1;

CREATE OR REFRESH MATERIALIZED VIEW silver_deposit_account (
  CONSTRAINT r8_cif_matches_customer EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW
)
COMMENT 'Deposit accounts mapped to the surviving customer (duplicate parties remapped)'
AS SELECT a.*, x.customer_id, x.party_id <> x.customer_id AS held_under_duplicate_party
FROM silver_deposit_account_latest a
LEFT JOIN silver_party_xref x ON x.party_id = a.cif_party_id;

CREATE OR REFRESH MATERIALIZED VIEW quarantine_deposit_account
COMMENT 'R8: deposit accounts whose CIF_NBR matches no ECIF party'
AS SELECT a.*, 'R8: CIF_NBR matches no ECIF party' AS reason
FROM silver_deposit_account_latest a
LEFT ANTI JOIN silver_party_xref x ON x.party_id = a.cif_party_id;

CREATE OR REFRESH MATERIALIZED VIEW silver_deposit_balance (
  CONSTRAINT r9_account_trusted EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT r10_ledger_present EXPECT (ledger_balance IS NOT NULL)
)
COMMENT 'Quarter-end balances per account (one row per account and snapshot date), for trusted accounts only'
AS SELECT
  CAST(trim(b.ACCT_NBR) AS BIGINT)            AS acct_nbr,
  to_date(b.SNAP_DT)                          AS snap_date,
  try_cast(b.LEDGER_BAL AS DECIMAL(14, 2))    AS ledger_balance,
  try_cast(b.AVG_BAL_QTD AS DECIMAL(14, 2))   AS avg_balance_qtd,
  try_cast(b.TOT_CR_AMT_QTD AS DECIMAL(14, 2)) AS credits_qtd,
  try_cast(b.TOT_DR_AMT_QTD AS DECIMAL(14, 2)) AS debits_qtd,
  try_cast(b.NSF_CNT_QTD AS INT)              AS nsf_count_qtd,
  a.product_code, a.customer_id, b._source_file
FROM bronze_deposit_balance b
LEFT JOIN silver_deposit_account a ON a.acct_nbr = CAST(trim(b.ACCT_NBR) AS BIGINT)
QUALIFY row_number() OVER (PARTITION BY b.ACCT_NBR, b.SNAP_DT ORDER BY b._ingested_at DESC, b._source_file DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW quarantine_deposit_balance
COMMENT 'R9: balance rows for accounts with no trusted customer'
AS SELECT b.*, 'R9: balance for an account with no trusted customer' AS reason
FROM bronze_deposit_balance b
LEFT ANTI JOIN silver_deposit_account a ON a.acct_nbr = CAST(trim(b.ACCT_NBR) AS BIGINT);

CREATE OR REFRESH MATERIALIZED VIEW silver_deposit_quarter
COMMENT 'One row per customer and quarter-end: checking and savings balances, flows and NSF events (inputs to cash-flow strain features)'
AS SELECT
  customer_id,
  snap_date AS quarter_end,
  sum(CASE WHEN product_code LIKE 'DDA%' THEN ledger_balance END)            AS checking_balance,
  sum(CASE WHEN product_code LIKE 'DDA%' THEN credits_qtd END)               AS checking_credits,
  sum(CASE WHEN product_code LIKE 'DDA%' THEN debits_qtd END)                AS checking_debits,
  sum(CASE WHEN product_code LIKE 'DDA%' THEN credits_qtd - debits_qtd END)  AS checking_net_flow,
  sum(CASE WHEN product_code IN ('SAV_REG', 'MMDA') THEN ledger_balance END) AS savings_balance,
  sum(CASE WHEN product_code IN ('SAV_REG', 'MMDA') THEN credits_qtd - debits_qtd END) AS savings_net_flow,
  sum(nsf_count_qtd)                                                         AS nsf_count,
  count(*)                                                                   AS accounts
FROM silver_deposit_balance
GROUP BY customer_id, snap_date;

-- ---------- Digital channel ----------
CREATE OR REFRESH MATERIALIZED VIEW silver_digital_quarter (
  CONSTRAINT r11_customer_known      EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT r12_period_matches_file EXPECT (period_end = file_period_end)
)
COMMENT 'One row per customer and quarter of digital activity, placed by periodEnd (late rows land in the right quarter)'
AS WITH d AS (
  SELECT
    CAST(trim(customerRef) AS BIGINT) AS party_id,
    to_date(periodEnd)                AS period_end,
    CAST(loginCount AS INT)           AS login_count,
    CAST(mobileActive AS BOOLEAN)     AS mobile_active,
    CAST(billPayCount AS INT)         AS bill_pay_count,
    CAST(eStatement AS BOOLEAN)       AS e_statement,
    last_day(make_date(CAST(substr(regexp_extract(_source_file, '/([0-9]{4}Q[1-4])/', 1), 1, 4) AS INT),
                       CAST(substr(regexp_extract(_source_file, '/([0-9]{4}Q[1-4])/', 1), 6, 1) AS INT) * 3, 1)) AS file_period_end,
    _source_file, _ingested_at
  FROM bronze_digital_activity
)
SELECT x.customer_id, d.* EXCEPT (_ingested_at)
FROM d LEFT JOIN silver_party_xref x ON x.party_id = d.party_id
QUALIFY row_number() OVER (PARTITION BY coalesce(x.customer_id, d.party_id), d.period_end ORDER BY d._ingested_at DESC, d._source_file DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW quarantine_digital
COMMENT 'R11: digital activity for a customerRef that matches no ECIF party'
AS SELECT b.*, 'R11: customerRef matches no ECIF party' AS reason
FROM bronze_digital_activity b
LEFT ANTI JOIN silver_party_xref x ON x.party_id = CAST(trim(b.customerRef) AS BIGINT);

-- ---------- Campaign tool: offers ----------
CREATE TEMPORARY VIEW v_offer AS
SELECT
  trim(o.offer_id)                                        AS offer_id,
  trim(o.campaign_cd)                                     AS campaign_cd,
  substr(trim(o.campaign_cd), 5)                          AS campaign_qtr,
  make_date(CAST(substr(o.campaign_cd, 5, 4) AS INT), (CAST(substr(o.campaign_cd, 10, 1) AS INT) - 1) * 3 + 1, 1) AS campaign_start,
  CAST(trim(o.cust_ref) AS BIGINT)                        AS party_id,
  x.customer_id,
  trim(o.offer_cd)                                        AS offer_cd,
  c.offer_variant,
  trim(o.channel_cd)                                      AS channel,
  to_date(o.drop_dt)                                      AS drop_date,
  trim(o.credit_tier_at_select)                           AS credit_tier,
  trim(o.income_band_at_select)                           AS income_band,
  o._source_file, o._ingested_at
FROM bronze_campaign_offer o
LEFT JOIN ref_offer_code c ON c.offer_cd = trim(o.offer_cd)
LEFT JOIN silver_party_xref x ON x.party_id = CAST(trim(o.cust_ref) AS BIGINT);

CREATE OR REFRESH MATERIALIZED VIEW silver_offer (
  CONSTRAINT r13_offer_code_known      EXPECT (offer_variant IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT r14_customer_known        EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT r15_drop_in_campaign_qtr  EXPECT (drop_date BETWEEN campaign_start AND last_day(add_months(campaign_start, 2)))
)
COMMENT 'One row per Gold offer sent, with the canonical offer variant (old and renamed codes mapped)'
AS SELECT * EXCEPT (_ingested_at)
FROM v_offer
QUALIFY row_number() OVER (PARTITION BY offer_id ORDER BY _ingested_at DESC, _source_file DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW quarantine_offer
COMMENT 'R13 and R14: offers with an unknown offer code or an unknown customer'
AS SELECT * EXCEPT (_ingested_at),
  CASE WHEN offer_variant IS NULL THEN 'R13: offer code not in the offer code map'
       ELSE 'R14: customer matches no ECIF party' END AS reason
FROM v_offer
WHERE offer_variant IS NULL OR customer_id IS NULL;

-- ---------- Campaign tool: responses (R18: re-sent file deduplicated by AUTO CDC on resp_id) ----------
CREATE TEMPORARY VIEW v_response AS
SELECT
  trim(resp_id)                                 AS resp_id,
  trim(offer_id)                                AS offer_id,
  to_date(resp_dt)                              AS resp_date,
  upper(trim(resp_status_cd))                   AS resp_status,
  NULLIF(trim(card_acct_ref), '')               AS card_acct_ref,
  CASE WHEN _source_file LIKE '%_RESEND.csv' THEN 0 ELSE 1 END AS file_priority,  -- the original file wins
  _source_file
FROM STREAM(bronze_campaign_response);

CREATE OR REFRESH STREAMING TABLE silver_response_latest
COMMENT 'Offer responses, one row per resp_id (AUTO CDC; the re-sent 2024Q2 file collapses onto the original)';

CREATE FLOW silver_response_cdc AS AUTO CDC INTO silver_response_latest
FROM STREAM(v_response)
KEYS (resp_id)
SEQUENCE BY file_priority
STORED AS SCD TYPE 1;

CREATE TEMPORARY VIEW v_response_checked AS
SELECT r.*, o.drop_date AS offer_drop_date
FROM silver_response_latest r
LEFT JOIN (SELECT trim(offer_id) AS offer_id, min(to_date(drop_dt)) AS drop_date
           FROM bronze_campaign_offer GROUP BY trim(offer_id)) o
  ON o.offer_id = r.offer_id;

CREATE OR REFRESH MATERIALIZED VIEW silver_response (
  CONSTRAINT r16_offer_exists        EXPECT (offer_drop_date IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT r17_response_after_drop EXPECT (offer_drop_date IS NULL OR resp_date >= offer_drop_date) ON VIOLATION DROP ROW,
  CONSTRAINT r19_status_known        EXPECT (resp_status IN ('ACCEPTED', 'APPLIED_NOT_APPROVED'))
)
COMMENT 'One row per valid offer response'
AS SELECT * FROM v_response_checked;

CREATE OR REFRESH MATERIALIZED VIEW quarantine_response
COMMENT 'R16 and R17: responses for offers that do not exist, or dated before the offer drop'
AS SELECT *,
  CASE WHEN offer_drop_date IS NULL THEN 'R16: offer_id does not exist'
       ELSE 'R17: response dated before the offer drop' END AS reason
FROM v_response_checked
WHERE offer_drop_date IS NULL OR resp_date < offer_drop_date;

-- ---------- Vendor report ----------
CREATE OR REFRESH MATERIALIZED VIEW silver_vendor_cohort (
  CONSTRAINT r20_rate_consistent EXPECT (offers_sent = 0 OR abs(accept_rate_pct - 100.0 * accepts / offers_sent) <= 0.01)
)
COMMENT 'Vendor cohort report, one row per campaign and one-dimension segment (vendor labels as sent)'
AS SELECT
  campaign AS campaign_cd, to_date(reportDate) AS report_date, vendorRef AS vendor_ref,
  r.dimension, r.segment,
  CAST(r.offersSent AS INT) AS offers_sent, CAST(r.accepts AS INT) AS accepts,
  CAST(r.acceptRatePct AS DOUBLE) AS accept_rate_pct,
  _source_file
FROM (SELECT *, explode(rows) AS r FROM bronze_vendor_report);

-- ---------- Public grocery prices ----------
CREATE OR REFRESH MATERIALIZED VIEW silver_cpi_month (
  CONSTRAINT r21_value_numeric EXPECT (cpi_value IS NOT NULL)
)
COMMENT 'BLS CPI-U food at home, South: one row per month. A published gap (-) is kept as NULL.'
AS SELECT DISTINCT
  trim(series_id) AS series_id,
  CAST(year AS INT) AS year,
  CAST(substr(period, 2) AS INT) AS month,
  make_date(CAST(year AS INT), CAST(substr(period, 2) AS INT), 1) AS month_start,
  try_cast(NULLIF(trim(value), '-') AS DOUBLE) AS cpi_value
FROM bronze_cpi_food
WHERE period LIKE 'M%' AND period <> 'M13';
