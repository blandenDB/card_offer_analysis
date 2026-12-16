# 01 Pipeline run

Collected 2026-12-10 16:58 UTC. Pipeline `card_offer_pipeline` (serverless, Lakeflow Spark Declarative Pipelines, SQL), publishing to `c360_bank.card_offer_analysis`. Source: the `landing` volume only (campaigns 2022Q1 to 2026Q1; 2026Q2 and 2026Q3 are still held back, so counts are lower than the all-period answer key).

## Updates (latest 4 of 15; all COMPLETED unless shown)
```
update_id                            | started                  | ended                    | seconds | final_state
-------------------------------------+--------------------------+--------------------------+---------+------------
6e109db3-47cd-42a2-b452-6479c20cb538 | 2026-12-10T16:03:46.340Z | 2026-12-10T16:05:23.628Z | 97.0    | COMPLETED  
a0cd9d06-58b7-4039-bf37-e1ba11f5479d | 2026-12-10T16:36:47.602Z | 2026-12-10T16:38:28.425Z | 101.0   | COMPLETED  
c0d8afa2-8109-451f-a49d-06251c6d44c6 | 2026-12-10T16:50:16.296Z | 2026-12-10T16:51:48.992Z | 93.0    | COMPLETED  
c23c6381-cf81-421c-bcc3-b629f164bde2 | 2026-12-10T16:56:25.165Z | 2026-12-10T16:58:01.982Z | 97.0    | COMPLETED  
```

## Rows per table (after the latest update)
```
table                         | rows     
------------------------------+----------
silver_party                  | 308,973  
silver_deposit_account_latest | 475,992  
silver_deposit_account        | 473,592  
silver_deposit_balance        | 9,014,413
silver_digital_quarter        | 4,170,581
silver_offer                  | 379,950  
silver_response_latest        | 14,633   
silver_response               | 14,383   
bronze_ecif_party             | 418,973  
bronze_deposit_account        | 489,523  
bronze_deposit_balance        | 9,058,153
bronze_digital_activity       | 4,170,581
bronze_campaign_offer         | 380,000  
bronze_campaign_response      | 15,570   
bronze_vendor_report          | 19       
bronze_cpi_food               | 82       
bronze_manifest               | 126      
bronze_ref_zip_region         | 39       
bronze_ref_branch             | 18       
bronze_ref_offer_code         | 4        
silver_party_xref             | 308,973  
silver_customer               | 300,000  
silver_deposit_quarter        | 5,616,412
silver_vendor_cohort          | 285      
silver_cpi_month              | 82       
quarantine_deposit_account    | 2,400    
quarantine_deposit_balance    | 43,740   
quarantine_digital            | 0        
quarantine_offer              | 50       
quarantine_response           | 250      
recon_file_control            | 150      
gold_price_context            | 19       
gold_offer_features           | 379,950  
gold_campaign_summary         | 57       
gold_cohort_acceptance        | 2,330    
gold_vendor_vs_bank           | 285      
```

## Expectations (from `event_log`, event_type = 'flow_progress')
Bronze streaming tables: summed over all updates (each file is read once). Materialized views: latest update.
```
dataset                  | rule                             | action | passed     | failed
-------------------------+----------------------------------+--------+------------+-------
bronze_campaign_offer    | r1_key_present                   | fail   | 760,000    | 0     
bronze_campaign_response | r1_key_present                   | fail   | 31,140     | 0     
bronze_cpi_food          | r1_key_present                   | fail   | 164        | 0     
bronze_deposit_account   | r1_key_present                   | fail   | 979,046    | 0     
bronze_deposit_balance   | r1_key_present                   | fail   | 18,116,306 | 0     
bronze_digital_activity  | r1_key_present                   | fail   | 8,341,162  | 0     
bronze_ecif_party        | r1_key_present                   | fail   | 837,946    | 0     
bronze_manifest          | r1_key_present                   | fail   | 252        | 0     
bronze_ref_branch        | r1_key_present                   | fail   | 36         | 0     
bronze_ref_offer_code    | r1_key_present                   | fail   | 8          | 0     
bronze_ref_zip_region    | r1_key_present                   | fail   | 78         | 0     
bronze_vendor_report     | r1_key_present                   | fail   | 38         | 0     
gold_offer_features      | features_before_campaign         | fail   | 379,950    | 0     
gold_price_context       | price_known_before_campaign      | fail   | 19         | 0     
gold_scoring_features    | scoring_features_before_campaign | warn   | 197,353    | 0     
recon_file_control       | r22_file_reconciled              | warn   | 149        | 1     
recon_file_control       | r2_file_not_empty                | fail   | 150        | 0     
silver_cpi_month         | r21_value_numeric                | warn   | 81         | 1     
silver_customer          | r3_income_present                | warn   | 287,964    | 12,036
silver_customer          | r4_credit_score_valid            | warn   | 295,464    | 4,536 
silver_customer          | r5_city_in_reference             | warn   | 299,960    | 40    
silver_customer          | r6_zip_in_reference              | warn   | 299,960    | 40    
silver_deposit_account   | r8_cif_matches_customer          | drop   | 473,592    | 2,400 
silver_deposit_balance   | r10_ledger_present               | warn   | 9,058,153  | 0     
silver_deposit_balance   | r9_account_trusted               | drop   | 9,014,413  | 43,740
silver_digital_quarter   | r11_customer_known               | drop   | 4,170,581  | 0     
silver_digital_quarter   | r12_period_matches_file          | warn   | 4,161,581  | 9,000 
silver_offer             | r13_offer_code_known             | drop   | 379,950    | 50    
silver_offer             | r14_customer_known               | drop   | 380,000    | 0     
silver_offer             | r15_drop_in_campaign_qtr         | warn   | 380,000    | 0     
silver_response          | r16_offer_exists                 | drop   | 14,483     | 150   
silver_response          | r17_response_after_drop          | drop   | 14,533     | 100   
silver_response          | r19_status_known                 | warn   | 14,633     | 0     
silver_vendor_cohort     | r20_rate_consistent              | warn   | 285        | 0     
```

## Quarantine (every DROP ROW rule keeps its rows here with a reason)
```
quarantine_table           | reason                                              | rows 
---------------------------+-----------------------------------------------------+------
quarantine_deposit_account | R8: CIF_NBR matches no ECIF party                   | 2400 
quarantine_deposit_balance | R9: balance for an account with no trusted customer | 43740
quarantine_offer           | R13: offer code not in the offer code map           | 50   
quarantine_response        | R17: response dated before the offer drop           | 100  
quarantine_response        | R16: offer_id does not exist                        | 150  
```
R7 dedupe: 8973 duplicate ECIF parties merged into a surviving customer.

## Reconciliation (`recon_file_control`)
```
status     | files | control_rows | landed_rows
-----------+-------+--------------+------------
RECONCILED | 149   | 14116944     | 14116944   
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
Counted every table, ran `databricks bundle run card_offer_pipeline` again with no new files (update `c23c6381-cf81-421c-bcc3-b629f164bde2`), counted again. Result: **no table changed** (36 of 36 tables identical).
