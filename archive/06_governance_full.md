# 06 Governance

Collected 2026-12-10 16:52 UTC. Unity Catalog policies on `c360_bank.card_offer_analysis`. Source: `src/governance/` and `src/pipeline/05_consumption.sql`.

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
Column masks:
```
table_name                | column_name      | function                                              
--------------------------+------------------+-------------------------------------------------------
customer_profile          | address_line_1   | c360_bank.card_offer_analysis.f_mask_contact          
customer_profile          | birth_date       | c360_bank.card_offer_analysis.f_mask_sensitive_date   
customer_profile          | credit_score     | c360_bank.card_offer_analysis.f_mask_sensitive_int    
customer_profile          | email            | c360_bank.card_offer_analysis.f_mask_contact          
customer_profile          | first_name       | c360_bank.card_offer_analysis.f_mask_contact          
customer_profile          | household_income | c360_bank.card_offer_analysis.f_mask_sensitive_decimal
customer_profile          | last_name        | c360_bank.card_offer_analysis.f_mask_contact          
next_campaign_target_list | address_line_1   | c360_bank.card_offer_analysis.f_mask_contact          
next_campaign_target_list | email            | c360_bank.card_offer_analysis.f_mask_contact          
next_campaign_target_list | first_name       | c360_bank.card_offer_analysis.f_mask_contact          
next_campaign_target_list | last_name        | c360_bank.card_offer_analysis.f_mask_contact          
offer_detail              | age_at_drop      | c360_bank.card_offer_analysis.f_mask_sensitive_int    
```
Definitions (the sensitive masks follow the same pattern with `sensitive_access`, returning NULL):
```sql
CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_region_filter(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: true if the caller is entitled to ALL regions or to this banking region'
RETURN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND (e.allowed_region = 'ALL' OR e.allowed_region = region));

CREATE OR REPLACE FUNCTION c360_bank.card_offer_analysis.f_mask_contact(v STRING)
RETURNS STRING
COMMENT 'Mask for name, email and street address: RESTRICTED unless the caller has contact_access'
RETURN CASE WHEN EXISTS (
  SELECT 1 FROM c360_bank.card_offer_analysis.entitlements e
  WHERE (e.principal = current_user() OR is_member(e.principal) OR is_account_group_member(e.principal))
    AND e.contact_access) THEN v ELSE 'RESTRICTED' END;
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
Column tags:
```
table_name       | column_name      | tag_name             | tag_value
-----------------+------------------+----------------------+----------
customer_profile | address_line_1   | arkterus_pii         | contact  
customer_profile | address_line_1   | class.street_address |          
customer_profile | age_group        | fair_lending         | protected
customer_profile | birth_date       | arkterus_pii         | sensitive
customer_profile | birth_date       | class.date_of_birth  |          
customer_profile | birth_date       | fair_lending         | protected
customer_profile | credit_score     | arkterus_sensitivity | financial
customer_profile | email            | arkterus_pii         | contact  
customer_profile | email            | class.email_address  |          
customer_profile | first_name       | arkterus_pii         | contact  
customer_profile | first_name       | class.name           |          
customer_profile | household_income | arkterus_sensitivity | financial
customer_profile | last_name        | arkterus_pii         | contact  
customer_profile | last_name        | class.name           |          
offer_detail     | age_at_drop      | class.age            |          
offer_detail     | age_at_drop      | fair_lending         | protected
offer_detail     | age_group        | fair_lending         | protected
```

## Lineage (system.access.table_lineage, main tables)
```
source                 | target                
-----------------------+-----------------------
silver_customer        | customer_profile      
gold_offer_features    | gold_cohort_acceptance
gold_price_context     | gold_offer_features   
silver_customer        | gold_offer_features   
silver_deposit_quarter | gold_offer_features   
silver_digital_quarter | gold_offer_features   
silver_offer           | gold_offer_features   
silver_response        | gold_offer_features   
gold_offer_features    | offer_detail          
ref_zip_region         | silver_customer       
silver_party           | silver_customer       
silver_party_xref      | silver_customer       
bronze_campaign_offer  | silver_offer          
ref_offer_code         | silver_offer          
silver_party_xref      | silver_offer          
```
