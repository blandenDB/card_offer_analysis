# 10 App

Collected 2026-12-10 15:07 UTC. Databricks App `card-offer-app` (Streamlit), deployed with the bundle. State RUNNING, compute ACTIVE. User scopes: sql, dashboards.genie. Resources (IDs via valueFrom in app.yaml): sql-warehouse, genie-space, lakebase.

## 1. Route checks (deployed app)
Streamlit serves one page (`/`) and its health and config routes; screens are tabs on that page.
```
route                     | status | bytes
--------------------------+--------+------
/                         | 200    | 7863 
/_stcore/health           | 200    | 2    
/_stcore/host-config      | 200    | 687  
/static/does-not-exist.js | 200    | 7863 
/ (no token)              | 302    | 485  
```
Unknown path returned 200 (Streamlit serves its page shell for unknown paths); without a token the platform returned 302 (redirect to sign-in).

## 2. The same screens as two personas
Persona switched by changing the demo owner's `entitlements` row; the app's data layer then reads with that user's token.

### P1_EXECUTIVE
Header badge: `P1_EXECUTIVE / ALL`; Target profiles rights: **approve or reject**. Campaign results (aggregate, not filtered): latest rate 2.5%, cohorts at or above 5%: 4.
Cohort explorer drill-down, Suburban / Middle Income / Super Prime, Gas and Groceries (`offer_detail`, region row filter):
```
banking_region        | channel | offers | accepts | rate
----------------------+---------+--------+---------+-----
Durham-Orange-Chatham | EMAIL   | 34     | 6       | 17.6
Durham-Orange-Chatham | MAIL    | 99     | 16      | 16.2
Durham-Orange-Chatham | MOBILE  | 20     | 3       | 15.0
East Wake-Johnston    | EMAIL   | 31     | 4       | 12.9
East Wake-Johnston    | MAIL    | 108    | 10      | 9.3 
East Wake-Johnston    | MOBILE  | 18     | 3       | 16.7
North Wake            | EMAIL   | 180    | 23      | 12.8
North Wake            | MAIL    | 497    | 68      | 13.7
North Wake            | MOBILE  | 76     | 8       | 10.5
Southwest Wake        | EMAIL   | 230    | 35      | 15.2
Southwest Wake        | MAIL    | 590    | 65      | 11.0
Southwest Wake        | MOBILE  | 77     | 11      | 14.3
```
### P2_REGIONAL_ANALYST
Header badge: `P2_REGIONAL_ANALYST / Southwest Wake`; Target profiles rights: **propose, hold, add notes**. Campaign results (aggregate, not filtered): latest rate 2.5%, cohorts at or above 5%: 4.
Cohort explorer drill-down, Suburban / Middle Income / Super Prime, Gas and Groceries (`offer_detail`, region row filter):
```
banking_region | channel | offers | accepts | rate
---------------+---------+--------+---------+-----
Southwest Wake | EMAIL   | 230    | 35      | 15.2
Southwest Wake | MAIL    | 590    | 65      | 11.0
Southwest Wake | MOBILE  | 77     | 11      | 14.3
```
Result: the drill-down shows 12 region-channel rows as P1 and 3 as P2 (P2 sees only Southwest Wake); the aggregate tiles are the same for both, as designed.

## 3. Record screen: approval rule and write path
Profile `GLD-2026Q4|GAS_GROCERIES|Suburban|50K_100K|SP` (rank 3).
- As P2, set status APPROVED: **blocked by the app: only an executive can approve or reject**.
- As P2, set ON_HOLD with owner, notes and due date through `update_profile` (the function the Save button calls): 1 row updated.
- Lakebase row now: `('ON_HOLD', 'Southwest Wake analyst', 'Hold: check the 2026Q3 drop before approving', datetime.date(2026, 12, 24), 'demo owner (as P2)')`
- History (newest first): notes: None -> Hold: check the 2026Q3 drop before approving by demo owner (as P2); owner: None -> Southwest Wake analyst by demo owner (as P2); status: PROPOSED -> ON_HOLD by demo owner (as P2); created: None -> PROPOSED by lakebase_sync job
- History rows: 112 before, 115 after (+3, one per changed field).

## 4. Ask Genie panel
Question: "What was the overall acceptance rate in the latest campaign?" Status COMPLETED; rows returned 1; answer: "In the latest campaign, **GLD-2026Q3** had **19,998 offers**, **494 accepts**, and an overall acceptance rate of **2.5%**. Based on **2.5%**, **GLD-2026Q3** was below the **3%** breakeven level."
SQL Genie ran:
```sql
SELECT `offers`, `accepts`, ROUND(try_divide(100.0 * `accepts`,`offers`), 1) AS `accept_rate_pct`
FROM `c360_bank`.`card_offer_analysis`.`gold_campaign_summary`
WHERE `campaign_cd` = 'GLD-2026Q3'
  AND `offer_variant` = 'ALL'
```

## 5. End-to-end edit through the deployed app (by a person, 2026-12-10)
The demo owner (persona P1) opened Target profiles in the deployed app and clicked Save twice. Lakebase `app.change_history` (newest first; the signed-in user's email is redacted here):
```
id  | business_key                                   | field  | old      | new      | changed_by
119 | GLD-2026Q4|GAS_GROCERIES|Suburban|50K_100K|SP  | status | ON_HOLD  | PROPOSED | <signed-in user>
118 | GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|PR | notes  |          | approved | <signed-in user>
117 | GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|PR | owner  |          | nan      | <signed-in user>
116 | GLD-2026Q4|GAS_GROCERIES|Suburban|100K_200K|PR | status | PROPOSED | APPROVED | <signed-in user>
```
Row 117 exposed a bug: an empty Owner field was saved as the text "nan" (pandas missing value). Fixed in `app.py` (missing values shown as blank) and the stored value cleared by a data fix, which the trigger also logged. Each Save produced one history row per changed field.
