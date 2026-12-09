# 01 Pipeline run

Collected 2026-12-09 21:48 UTC. Pipeline `card_offer_pipeline` (serverless, Lakeflow Spark Declarative Pipelines, SQL), publishing to `c360_bank.card_offer_analysis`. Source: the `landing` volume only (campaigns 2022Q1 to 2026Q1; 2026Q2 and 2026Q3 are still held back, so counts are lower than the all-period answer key).

## Updates
```
update_id                            | started                  | ended                    | seconds | final_state
-------------------------------------+--------------------------+--------------------------+---------+------------
68314d68-2237-4a47-81d1-90bb21663b35 | 2026-12-09T21:34:03.711Z | 2026-12-09T21:36:51.659Z | 168.0   | COMPLETED  
71a25ab4-a93e-4b72-8623-2ac92e5fdd97 | 2026-12-09T21:43:15.543Z | 2026-12-09T21:45:11.758Z | 116.0   | COMPLETED  
20e021c8-00e2-46f4-b706-02cb93c58c87 | 2026-12-09T21:46:38.994Z | 2026-12-09T21:48:06.743Z | 88.0    | COMPLETED  
```

## Rows per table (after the latest update)
```
table                         | rows     
------------------------------+----------
silver_party                  | 303,226  
silver_deposit_account_latest | 440,707  
silver_deposit_account        | 437,991  
silver_deposit_balance        | 8,118,353
silver_digital_quarter        | 3,762,948
silver_offer                  | 339,955  
silver_response_latest        | 12,955   
silver_response               | 12,727   
bronze_ecif_party             | 403,226  
bronze_deposit_account        | 452,314  
bronze_deposit_balance        | 8,162,806
bronze_digital_activity       | 3,762,948
bronze_campaign_offer         | 340,000  
bronze_campaign_response      | 13,892   
bronze_vendor_report          | 17       
bronze_cpi_food               | 82       
bronze_manifest               | 114      
bronze_ref_zip_region         | 39       
bronze_ref_branch             | 18       
bronze_ref_offer_code         | 4        
silver_party_xref             | 303,226  
silver_customer               | 295,481  
silver_deposit_quarter        | 5,060,912
silver_vendor_cohort          | 255      
silver_cpi_month              | 82       
quarantine_deposit_account    | 2,716    
quarantine_deposit_balance    | 44,453   
quarantine_digital            | 0        
quarantine_offer              | 45       
quarantine_response           | 228      
recon_file_control            | 136      
gold_price_context            | 17       
gold_offer_features           | 339,955  
gold_campaign_summary         | 51       
gold_cohort_acceptance        | 2,083    
gold_vendor_vs_bank           | 255      
```

## Expectations (from `event_log`, event_type = 'flow_progress')
Bronze streaming tables: summed over all updates (each file is read once). Materialized views: latest update.
```
dataset                  | rule                        | action | passed    | failed
-------------------------+-----------------------------+--------+-----------+-------
bronze_campaign_offer    | r1_key_present              | fail   | 340,000   | 0     
bronze_campaign_response | r1_key_present              | fail   | 13,892    | 0     
bronze_cpi_food          | r1_key_present              | fail   | 82        | 0     
bronze_deposit_account   | r1_key_present              | fail   | 452,314   | 0     
bronze_deposit_balance   | r1_key_present              | fail   | 8,162,806 | 0     
bronze_digital_activity  | r1_key_present              | fail   | 3,762,948 | 0     
bronze_ecif_party        | r1_key_present              | fail   | 403,226   | 0     
bronze_manifest          | r1_key_present              | fail   | 114       | 0     
bronze_ref_branch        | r1_key_present              | fail   | 18        | 0     
bronze_ref_offer_code    | r1_key_present              | fail   | 4         | 0     
bronze_ref_zip_region    | r1_key_present              | fail   | 39        | 0     
bronze_vendor_report     | r1_key_present              | fail   | 17        | 0     
gold_offer_features      | features_before_campaign    | fail   | 339,955   | 0     
gold_price_context       | price_known_before_campaign | fail   | 17        | 0     
recon_file_control       | r22_file_reconciled         | warn   | 135       | 1     
recon_file_control       | r2_file_not_empty           | fail   | 136       | 0     
silver_cpi_month         | r21_value_numeric           | warn   | 81        | 1     
silver_customer          | r3_income_present           | warn   | 283,603   | 11,878
silver_customer          | r4_credit_score_valid       | warn   | 291,027   | 4,454 
silver_customer          | r5_city_in_reference        | warn   | 295,441   | 40    
silver_customer          | r6_zip_in_reference         | warn   | 295,441   | 40    
silver_deposit_account   | r8_cif_matches_customer     | drop   | 437,991   | 2,716 
silver_deposit_balance   | r10_ledger_present          | warn   | 8,162,806 | 0     
silver_deposit_balance   | r9_account_trusted          | drop   | 8,118,353 | 44,453
silver_digital_quarter   | r11_customer_known          | drop   | 3,762,948 | 0     
silver_digital_quarter   | r12_period_matches_file     | warn   | 3,753,948 | 9,000 
silver_offer             | r13_offer_code_known        | drop   | 339,955   | 45    
silver_offer             | r14_customer_known          | drop   | 340,000   | 0     
silver_offer             | r15_drop_in_campaign_qtr    | warn   | 340,000   | 0     
silver_response          | r16_offer_exists            | drop   | 12,816    | 139   
silver_response          | r17_response_after_drop     | drop   | 12,866    | 89    
silver_response          | r19_status_known            | warn   | 12,955    | 0     
silver_vendor_cohort     | r20_rate_consistent         | warn   | 255       | 0     
```

## Quarantine (every DROP ROW rule keeps its rows here with a reason)
```
quarantine_table           | reason                                              | rows 
---------------------------+-----------------------------------------------------+------
quarantine_deposit_account | R8: CIF_NBR matches no ECIF party                   | 2716 
quarantine_deposit_balance | R9: balance for an account with no trusted customer | 44453
quarantine_offer           | R13: offer code not in the offer code map           | 45   
quarantine_response        | R17: response dated before the offer drop           | 89   
quarantine_response        | R16: offer_id does not exist                        | 139  
```
R7 dedupe: 7745 duplicate ECIF parties merged into a surviving customer.

## Reconciliation (`recon_file_control`)
```
status     | files | control_rows | landed_rows
-----------+-------+--------------+------------
RECONCILED | 135   | 12719300     | 12719300   
BREAK      | 1     | 417341       | 416141     
```
Breaks:
```
period | file_name                 | control_count | landed_rows | break_detail                                                                                    
-------+---------------------------+---------------+-------------+-------------------------------------------------------------------------------------------------
2025Q2 | DEP_BAL_SNAP_20250630.csv | 417341        | 416141      | rows: manifest 417341, landed 416141; ledger total: manifest 4869034536.92, landed 4855535591.47
```
Re-sent response file (R18 dedupe):
```
file_name                                      | landed_rows | loaded_rows | quarantined_rows | deduplicated_rows | status    
-----------------------------------------------+-------------+-------------+------------------+-------------------+-----------
GOLD_OFFER_RESP_GLD-2024Q2_20241003.csv        | 937         | 922         | 15               | 0                 | RECONCILED
GOLD_OFFER_RESP_GLD-2024Q2_20241009_RESEND.csv | 937         | 0           | 0                | 937               | RECONCILED
```

## Rerun test
Counted every table, ran `databricks bundle run card_offer_pipeline` again with no new files (update `20e021c8-00e2-46f4-b706-02cb93c58c87`), counted again. Result: **no table changed** (36 of 36 tables identical).
