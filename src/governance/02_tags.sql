-- =====================================================================================
-- GOVERNANCE 2 of 3: tags on sensitive columns. Runs AFTER the pipeline (the consumption tables must exist).
-- Rerun-safe. Pipeline tables (bronze, silver, quarantine, gold_offer_features) get no
-- persona grants.
-- Tag keys: the platform's standard class.* classification tags, fair_lending, and
-- arkterus_* keys (this shared account already has governed policies on pii, sensitivity
-- and data_layer with other allowed values).
-- =====================================================================================

-- ---------- Tags: consumption tables ----------
ALTER TABLE c360_bank.card_offer_analysis.customer_profile SET TAGS ('arkterus_layer' = 'consumption', 'arkterus_contains_pii' = 'true');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN first_name       SET TAGS ('class.name' = '', 'arkterus_pii' = 'contact');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN last_name        SET TAGS ('class.name' = '', 'arkterus_pii' = 'contact');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN email            SET TAGS ('class.email_address' = '', 'arkterus_pii' = 'contact');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN address_line_1   SET TAGS ('class.street_address' = '', 'arkterus_pii' = 'contact');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN birth_date       SET TAGS ('class.date_of_birth' = '', 'fair_lending' = 'protected', 'arkterus_pii' = 'sensitive');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN age_group        SET TAGS ('fair_lending' = 'protected');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN age_group        UNSET TAGS ('arkterus_fair_lending');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN household_income SET TAGS ('arkterus_sensitivity' = 'financial');
ALTER TABLE c360_bank.card_offer_analysis.customer_profile ALTER COLUMN credit_score     SET TAGS ('arkterus_sensitivity' = 'financial');

ALTER TABLE c360_bank.card_offer_analysis.offer_detail SET TAGS ('arkterus_layer' = 'consumption', 'arkterus_contains_pii' = 'false');
ALTER TABLE c360_bank.card_offer_analysis.offer_detail ALTER COLUMN age_at_drop SET TAGS ('class.age' = '', 'fair_lending' = 'protected');
ALTER TABLE c360_bank.card_offer_analysis.offer_detail ALTER COLUMN age_group   SET TAGS ('fair_lending' = 'protected');

-- ---------- Tags: where the PII comes from (pipeline tables; no persona has access) ----------
ALTER TABLE c360_bank.card_offer_analysis.silver_customer SET TAGS ('arkterus_layer' = 'silver', 'arkterus_contains_pii' = 'true');
ALTER TABLE c360_bank.card_offer_analysis.silver_customer ALTER COLUMN email      SET TAGS ('class.email_address' = '', 'arkterus_pii' = 'contact');
ALTER TABLE c360_bank.card_offer_analysis.silver_customer ALTER COLUMN birth_date SET TAGS ('class.date_of_birth' = '', 'fair_lending' = 'protected', 'arkterus_pii' = 'sensitive');
ALTER TABLE c360_bank.card_offer_analysis.bronze_ecif_party SET TAGS ('arkterus_layer' = 'bronze', 'arkterus_contains_pii' = 'true');
ALTER TABLE c360_bank.card_offer_analysis.entitlements SET TAGS ('arkterus_layer' = 'governance');

-- Grants are generated from the entitlements table by src/governance/03_apply_grants.py
-- (a SQL task splits files at semicolons, so a FOR loop cannot live in this file).
