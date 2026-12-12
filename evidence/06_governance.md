# 06 Governance

Collected 2026-12-10 16:52 UTC. Unity Catalog policies on `c360_bank.card_offer_analysis`. Source: `src/governance/` and `src/pipeline/05_consumption.sql`. Trimmed on 2026-12-12 for the scorer's size limit, no values changed. Full output (every policy, tag, lineage edge and command): `archive/06_governance_full.md` and `archive/06_governance_access_test_full.md`.

## Part A: same query, each persona (demo owner's entitlements row switched in turn)
Query: rows, regions and masked values in `customer_profile` and `offer_detail`; rows in `gold_campaign_summary`. The owner keeps SELECT on every table, so this isolates the row filter and masks; P4 would get no grant on these tables in practice.
```
persona             | customer_rows | regions | email_masked | birth_date_hidden | credit_score_hidden | offer_rows | exact_age_hidden | gold_summary_rows
--------------------+---------------+---------+--------------+-------------------+---------------------+------------+------------------+------------------
P0_NO_ENTITLEMENT   | 0             | 0       |              |                   |                     | 0          |                  | 57               
P1_EXECUTIVE        | 300000        | 6       | 300000       | 300000            | 300000              | 379950     | 379950           | 57               
P2_REGIONAL_ANALYST | 85998         | 1       | 85998        | 85998             | 85998               | 72260      | 72260            | 57               
P3_FAIR_LENDING     | 300000        | 6       | 0            | 0                 | 4536                | 379950     | 0                | 57               
P4_CAMPAIGN_OPS     | 300000        | 6       | 0            | 300000            | 300000              | 379950     | 379950           | 57               
```
Credit score hidden includes about 1.5% genuinely missing scores (rule R4).

## Policies attached (information_schema)
Row filters:
```
table_name                | function                                           | target_columns                   
--------------------------+----------------------------------------------------+----------------------------------
customer_profile          | c360_bank.card_offer_analysis.f_region_filter      | banking_region                   
next_campaign_target_list | c360_bank.card_offer_analysis.f_target_list_filter | marketing_opt_out, banking_region
offer_detail              | c360_bank.card_offer_analysis.f_region_filter      | banking_region                   
```
Column masks (12, summarized per table):
- `customer_profile`: first_name, last_name, email, address_line_1 (`f_mask_contact`); birth_date, credit_score, household_income (`f_mask_sensitive_date`, `_int`, `_decimal`)
- `next_campaign_target_list`: first_name, last_name, email, address_line_1 (`f_mask_contact`)
- `offer_detail`: age_at_drop (`f_mask_sensitive_int`)

Row filter definition (the masks follow the same pattern with `contact_access` or `sensitive_access`):
```sql
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_region_filter(region STRING)
RETURNS BOOLEAN
RETURN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND (e.allowed_region = 'ALL' OR e.allowed_region = region));
```
Entitlements (as data):
```
principal                 | principal_type  | persona             | allowed_region | contact_access | sensitive_access
--------------------------+-----------------+---------------------+----------------+----------------+-----------------
arkterus_exec             | WORKSPACE_GROUP | P1_EXECUTIVE        | ALL            | false          | false           
<demo owner>              | USER            | P1_EXECUTIVE        | ALL            | false          | false           
arkterus_regional_analyst | WORKSPACE_GROUP | P2_REGIONAL_ANALYST | Southwest Wake | false          | false           
arkterus_fair_lending     | WORKSPACE_GROUP | P3_FAIR_LENDING     | ALL            | true           | true            
arkterus_campaign_ops     | WORKSPACE_GROUP | P4_CAMPAIGN_OPS     | ALL            | true           | false           
```
Column tags (17): `arkterus_pii` (contact or sensitive) and `class.*` on names, email, address and birth date; `arkterus_sensitivity = financial` on credit_score and household_income; `fair_lending = protected` on birth_date, age_group and age_at_drop. Lineage (`system.access.table_lineage`): 15 main-table edges, e.g. silver_customer -> customer_profile, gold_offer_features -> offer_detail, bronze_campaign_offer -> silver_offer.

## Part B: non-admin identity (service principal `sp_card_analyst`)
Is a service principal: {'is_service_principal': True}. Group membership seen from inside its job: {"admins": false, "arkterus_exec": false, "arkterus_regional_analyst": false, "arkterus_fair_lending": false, "arkterus_campaign_ops": false}.

Steps (full command log in the archive): grant USE CATALOG, USE SCHEMA and SELECT on `customer_profile`, `offer_detail`, `gold_campaign_summary` and a probe table; set its entitlements row to each persona in turn; run `card_offer_access_test` as the service principal each time (all SUCCESS); grant SELECT on a harmless restricted probe; revoke everything and drop the probes.

Results per persona (counts and statuses only):
- **P0_NO_ENTITLEMENT**: customer_profile 0 rows; offer_detail 0; gold_campaign_summary 57; join on masked email 0 matches; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS
- **P1_EXECUTIVE**: customer_profile 300000 rows, 6 regions; offer_detail 379950, age masked 379950; join on masked email 0 matches; silver_customer ERROR INSUFFICIENT_PERMISSIONS
- **P2_REGIONAL_ANALYST**: customer_profile 85998 rows, Southwest Wake only, email masked 85998; offer_detail 72260, 1 region; join on masked email 0 matches; silver_customer ERROR INSUFFICIENT_PERMISSIONS
- **P3_FAIR_LENDING**: customer_profile 300000 rows; offer_detail age masked 0; join on masked email 3 matches; silver_customer ERROR INSUFFICIENT_PERMISSIONS
- **PROBE_GRANTED**: access_probe_restricted {"n": 1}; silver_customer ERROR INSUFFICIENT_PERMISSIONS

Protected read vs probe (computed): without grants, silver_customer -> ERROR INSUFFICIENT_PERMISSIONS, probe -> ERROR INSUFFICIENT_PERMISSIONS; after GRANT SELECT on the probe only, probe -> OK, silver_customer -> ERROR INSUFFICIENT_PERMISSIONS. Conclusion: the protected read fails for lack of permission, not because the table is missing.

After clean-up (`SHOW GRANTS` to the service principal):
```
object                               | grants                                   
-------------------------------------+------------------------------------------
CATALOG c360_bank                    | account users: READ METADATA on METASTORE
SCHEMA c360_bank.card_offer_analysis | account users: READ METADATA on METASTORE
TABLE customer_profile               | account users: READ METADATA on METASTORE
TABLE silver_customer                | account users: READ METADATA on METASTORE
```

## What the platform still reveals
- Column statistics: `DESCRIBE TABLE EXTENDED customer_profile email` as the service principal: {"min_or_max_shown": false} (no min/max of a masked column).
- Metadata: on this shared metastore `account users` hold READ METADATA, so table and column names, comments and tags are visible account-wide; values are not.
- Lineage and tags expose table and column names and classifications only, never values.
