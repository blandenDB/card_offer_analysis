-- =====================================================================================
-- GOVERNANCE 1 of 3: entitlements as data, and the policy functions that read them.
-- Runs BEFORE the pipeline: the consumption tables (customer_profile, offer_detail)
-- attach these functions in their definitions. Function bodies use literal object names.
-- A principal matches a row if it IS the principal (user or service principal) or is a
-- member of it (workspace group via is_member, account group via is_account_group_member).
-- Several matching rows combine: the widest scope wins.
-- =====================================================================================

CREATE TABLE IF NOT EXISTS c360_bank.card_offer_analysis.entitlements (
  principal        STRING  NOT NULL COMMENT 'User email, service principal application ID, or group name',
  principal_type   STRING  NOT NULL COMMENT 'USER, SERVICE_PRINCIPAL, ACCOUNT_GROUP (gets grants) or WORKSPACE_GROUP (policies only: Unity Catalog cannot grant to workspace-local groups)',
  persona          STRING  NOT NULL COMMENT 'P1_EXECUTIVE, P2_REGIONAL_ANALYST, P3_FAIR_LENDING, P4_CAMPAIGN_OPS',
  allowed_region   STRING  NOT NULL COMMENT 'ALL, or one banking region (customer-level rows outside it are filtered out)',
  contact_access   BOOLEAN NOT NULL COMMENT 'May see name, email and street address',
  sensitive_access BOOLEAN NOT NULL COMMENT 'May see birth date, exact age, exact income and credit score',
  note             STRING           COMMENT 'Why this access exists',
  updated_at       TIMESTAMP        COMMENT 'Last change'
)
COMMENT 'Who may see what. Access changes are row changes in this table, not code changes.';

-- Persona groups (reset to the agreed scope on every run)
MERGE INTO c360_bank.card_offer_analysis.entitlements t
USING (SELECT * FROM VALUES
  ('arkterus_exec',             'WORKSPACE_GROUP', 'P1_EXECUTIVE',        'ALL',            false, false, 'CDO and EVP - Data Analytics: all regions, no contact or sensitive fields'),
  ('arkterus_regional_analyst', 'WORKSPACE_GROUP', 'P2_REGIONAL_ANALYST', 'Southwest Wake', false, false, 'Analyst covering one banking region'),
  ('arkterus_fair_lending',     'WORKSPACE_GROUP', 'P3_FAIR_LENDING',     'ALL',            true,  true,  'Fair-lending and compliance review (FCRA, ECOA)'),
  ('arkterus_campaign_ops',     'WORKSPACE_GROUP', 'P4_CAMPAIGN_OPS',     'ALL',            true,  false, 'Sends the approved target file; needs contact fields only')
  AS s(principal, principal_type, persona, allowed_region, contact_access, sensitive_access, note)) s
ON t.principal = s.principal
WHEN MATCHED THEN UPDATE SET persona = s.persona, principal_type = s.principal_type, allowed_region = s.allowed_region,
  contact_access = s.contact_access, sensitive_access = s.sensitive_access, note = s.note, updated_at = current_timestamp()
WHEN NOT MATCHED THEN INSERT (principal, principal_type, persona, allowed_region, contact_access, sensitive_access, note, updated_at)
  VALUES (s.principal, s.principal_type, s.persona, s.allowed_region, s.contact_access, s.sensitive_access, s.note, current_timestamp());

-- The identity that runs this job (the demo owner) starts as an Executive; never overwritten here,
-- so a persona switch made for a demo or test stays until it is changed back.
MERGE INTO c360_bank.card_offer_analysis.entitlements t
USING (SELECT current_user() AS principal) s
ON t.principal = s.principal
WHEN NOT MATCHED THEN INSERT (principal, principal_type, persona, allowed_region, contact_access, sensitive_access, note, updated_at)
  VALUES (s.principal, 'USER', 'P1_EXECUTIVE', 'ALL', false, false, 'Demo owner', current_timestamp());

-- ---------- Row filter: banking region ----------
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_region_filter(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: true if the caller is entitled to ALL regions or to this banking region'
RETURN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND (e.allowed_region = 'ALL' OR e.allowed_region = region));

-- ---------- Column masks ----------
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_contact(v STRING)
RETURNS STRING
COMMENT 'Mask for name, email and street address: RESTRICTED unless the caller has contact_access'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND e.contact_access) THEN v ELSE 'RESTRICTED' END;

CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_sensitive_date(v DATE)
RETURNS DATE
COMMENT 'Mask for birth date: NULL unless the caller has sensitive_access'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND e.sensitive_access) THEN v ELSE NULL END;

CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_sensitive_int(v INT)
RETURNS INT
COMMENT 'Mask for credit score and exact age: NULL unless the caller has sensitive_access'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND e.sensitive_access) THEN v ELSE NULL END;

CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_sensitive_decimal(v DECIMAL(12, 2))
RETURNS DECIMAL(12, 2)
COMMENT 'Mask for exact household income: NULL unless the caller has sensitive_access'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND e.sensitive_access) THEN v ELSE NULL END;

-- ---------- Who am I? (used by the app to decide what the signed-in user may do) ----------
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_my_persona()
RETURNS STRING
COMMENT 'Personas of the caller as PERSONA:REGION, comma separated (empty if none). Lets the app apply approval rules without reading entitlements.'
RETURN (
  SELECT coalesce(concat_ws(',', sort_array(collect_set(concat(e.persona, ':', e.allowed_region)))), '')
  FROM c360_bank.card_offer_analysis.entitlements e
  WHERE e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal));

-- ---------- Target list (campaign operations): opted-out customers never appear ----------
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_target_list_filter(opted_out BOOLEAN, region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter for next_campaign_target_list: never an opted-out customer, and only regions the caller is entitled to'
RETURN NOT coalesce(opted_out, true) AND EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND (e.allowed_region = 'ALL' OR e.allowed_region = region));
