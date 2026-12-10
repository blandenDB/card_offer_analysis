# 07 Lakebase

Collected 2026-12-10 14:19 UTC. Lakebase Autoscaling project `card-offer-lakebase`, branch `production`, read-write endpoint `primary`, database `card_offer`. Connection: short-lived OAuth database credential from the Databricks SDK as the Postgres password, `sslmode=require` (no stored password; `psql` is not installed locally, so the same SQL runs through psycopg).

Branch state: READY; endpoint type ENDPOINT_TYPE_READ_WRITE, state ACTIVE, autoscaling 1.0-1.0 CU.

## Tables and row counts
Machine-owned (synced, read-only, schema `card_offer_analysis`) and human-owned (native, schema `app`):
```
table_schema        | table_name               | rows
--------------------+--------------------------+-----
app                 | change_history           | 109 
app                 | target_profile           | 106 
app                 | writeup_review           | 3   
card_offer_analysis | lb_campaign_summary      | 57  
card_offer_analysis | lb_cohort_history        | 2330
card_offer_analysis | lb_target_profile_scores | 106 
card_offer_analysis | lb_writeup_draft         | 3   
```
## Target profiles by status (before the test)
```
status   | profiles
---------+---------
PROPOSED | 106     
```
```
status | writeups
-------+---------
DRAFT  | 3       
```
## Sample row (human-owned columns joined to the synced machine-owned columns)
```
profile_key                                    | cohort_label                                 | offer_label                     | eligible_customers | expected_pct | top_drivers                                                            | ai_next_action                                                         | scores_refreshed_at              | status   | owner | notes | due_date   | updated_by       
-----------------------------------------------+----------------------------------------------+---------------------------------+--------------------+--------------+------------------------------------------------------------------------+------------------------------------------------------------------------+----------------------------------+----------+-------+-------+------------+------------------
GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|SP | Suburban / Upper Middle Income / Super Prime | Gas and Groceries (3% cashback) | 14566              | 8.4          | geo_type=Suburban (+54 pts); income_band=100K_200K (+31 pts); credit_t | Recommendation: Before sending the offer to all 14,566 eligible custom | 2026-12-10 14:15:13.903648+00:00 | PROPOSED |       |       | 2026-12-24 | lakebase_sync job
```
## Edit-survives-refresh test
1. Edit by hand:
```sql
UPDATE app.target_profile SET status = 'APPROVED', owner = 'EVP - Data Analytics',
                     notes = 'Approved for GLD-2026Q4: strongest Gas and Groceries cohort', decided_at = now(), updated_by = 'demo owner'
              WHERE profile_key = 'GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|SP'
```
2. Rerun the full refresh (job `card_offer_serve`: serving tables, snapshot sync, insert missing keys): TERMINATED SUCCESS. app_tables summary: `{"profiles_in_gold": 106, "profiles_inserted": 0, "writeups_inserted": 0, "target_profile_by_status": {"APPROVED": 1, "PROPOSED": 105}, "history_rows": 112, "app_sp_granted": false}`
3. The same row after the refresh:
```
profile_key                                    | cohort_label                                 | offer_label                     | eligible_customers | expected_pct | top_drivers                                                            | ai_next_action                                                         | scores_refreshed_at              | status   | owner                | notes                                                       | due_date   | updated_by
-----------------------------------------------+----------------------------------------------+---------------------------------+--------------------+--------------+------------------------------------------------------------------------+------------------------------------------------------------------------+----------------------------------+----------+----------------------+-------------------------------------------------------------+------------+-----------
GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|SP | Suburban / Upper Middle Income / Super Prime | Gas and Groceries (3% cashback) | 14566              | 8.4          | geo_type=Suburban (+54 pts); income_band=100K_200K (+31 pts); credit_t | Recommendation: Before sending the offer to all 14,566 eligible custom | 2026-12-10 14:19:57.864554+00:00 | APPROVED | EVP - Data Analytics | Approved for GLD-2026Q4: strongest Gas and Groceries cohort | 2026-12-24 | demo owner
```
Result: human edit **survived**; synced scores **refreshed** (refreshed_at 2026-12-10 14:15:13.903648+00:00 -> 2026-12-10 14:19:57.864554+00:00).
## History for this profile (one row per change; written by a trigger)
```
id  | table_name     | field   | old_value | new_value                                          | changed_by        | changed_at                      
----+----------------+---------+-----------+----------------------------------------------------+-------------------+---------------------------------
1   | target_profile | created |           | PROPOSED                                           | lakebase_sync job | 2026-12-10 14:17:43.133405+00:00
110 | target_profile | status  | PROPOSED  | APPROVED                                           | demo owner        | 2026-12-10 14:19:21.762505+00:00
111 | target_profile | owner   |           | EVP - Data Analytics                               | demo owner        | 2026-12-10 14:19:21.762505+00:00
112 | target_profile | notes   |           | Approved for GLD-2026Q4: strongest Gas and Groceri | demo owner        | 2026-12-10 14:19:21.762505+00:00
```
History rows in total: 109 before the edit, 112 after the edit and refresh (+3: the 3 changed fields; the refresh added no rows because no new keys arrived).
## Allowed values
`UPDATE app.target_profile SET status = 'MAYBE' ...` -> rejected by the database: new row for relation "target_profile" violates check constraint "target_profile_status_check".
Target profiles by status (after the test):
```
status   | profiles
---------+---------
APPROVED | 1       
PROPOSED | 105     
```
