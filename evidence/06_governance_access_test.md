# 06 Governance: non-admin access test

Collected 2026-12-10 16:52 UTC. Companion to `06_governance.md`.


## Part B: non-admin identity (service principal `sp_card_analyst`)
Is a service principal: {'is_service_principal': True}. Group membership seen from inside its job: {"admins": false, "arkterus_exec": false, "arkterus_regional_analyst": false, "arkterus_fair_lending": false, "arkterus_campaign_ops": false}.

Commands and results, in order:
```
CREATE OR REPLACE TABLE c360_bank.card_offer_analysis.access_probe_emails COMMENT 'Access test: 3 emails of Southwest Wake customers (synthe
    -> OK (0 rows)
CREATE OR REPLACE TABLE c360_bank.card_offer_analysis.access_probe_restricted COMMENT 'Access test: harmless table with the same permissions
    -> OK (0 rows)
SCIM: groups of sp_card_analyst
    -> none
SHOW GRANTS `<sp_card_analyst>` ON TABLE c360_bank.card_offer_analysis.silver_customer
    -> OK (1 rows)
  -> effective grants on silver_customer before the test
    -> account users: READ METADATA on METASTORE
GRANT USE CATALOG ON CATALOG c360_bank TO `<sp_card_analyst>`
    -> OK
GRANT USE SCHEMA ON SCHEMA c360_bank.card_offer_analysis TO `<sp_card_analyst>`
    -> OK
GRANT SELECT ON TABLE c360_bank.card_offer_analysis.customer_profile TO `<sp_card_analyst>`
    -> OK
GRANT SELECT ON TABLE c360_bank.card_offer_analysis.offer_detail TO `<sp_card_analyst>`
    -> OK
GRANT SELECT ON TABLE c360_bank.card_offer_analysis.gold_campaign_summary TO `<sp_card_analyst>`
    -> OK
GRANT SELECT ON TABLE c360_bank.card_offer_analysis.access_probe_emails TO `<sp_card_analyst>`
    -> OK
DELETE FROM c360_bank.card_offer_analysis.entitlements WHERE principal = '<sp_card_analyst>'
    -> OK (1 rows)
databricks bundle run card_offer_access_test --params label=P0_NO_ENTITLEMENT   (runs AS sp_card_analyst)
    -> SUCCESS
MERGE INTO c360_bank.card_offer_analysis.entitlements t USING (SELECT '<sp_card_analyst>' AS principal) s ON t.principal = s.principal
     
    -> OK (1 rows)
databricks bundle run card_offer_access_test --params label=P1_EXECUTIVE   (runs AS sp_card_analyst)
    -> SUCCESS
MERGE INTO c360_bank.card_offer_analysis.entitlements t USING (SELECT '<sp_card_analyst>' AS principal) s ON t.principal = s.principal
     
    -> OK (1 rows)
databricks bundle run card_offer_access_test --params label=P2_REGIONAL_ANALYST   (runs AS sp_card_analyst)
    -> SUCCESS
MERGE INTO c360_bank.card_offer_analysis.entitlements t USING (SELECT '<sp_card_analyst>' AS principal) s ON t.principal = s.principal
     
    -> OK (1 rows)
databricks bundle run card_offer_access_test --params label=P3_FAIR_LENDING   (runs AS sp_card_analyst)
    -> SUCCESS
GRANT SELECT ON TABLE c360_bank.card_offer_analysis.access_probe_restricted TO `<sp_card_analyst>`
    -> OK
databricks bundle run card_offer_access_test --params label=PROBE_GRANTED   (runs AS sp_card_analyst)
    -> SUCCESS
REVOKE SELECT ON TABLE c360_bank.card_offer_analysis.customer_profile FROM `<sp_card_analyst>`
    -> OK
REVOKE SELECT ON TABLE c360_bank.card_offer_analysis.offer_detail FROM `<sp_card_analyst>`
    -> OK
REVOKE SELECT ON TABLE c360_bank.card_offer_analysis.gold_campaign_summary FROM `<sp_card_analyst>`
    -> OK
REVOKE SELECT ON TABLE c360_bank.card_offer_analysis.access_probe_emails FROM `<sp_card_analyst>`
    -> OK
REVOKE SELECT ON TABLE c360_bank.card_offer_analysis.access_probe_restricted FROM `<sp_card_analyst>`
    -> OK
REVOKE USE SCHEMA ON SCHEMA c360_bank.card_offer_analysis FROM `<sp_card_analyst>`
    -> OK
REVOKE USE CATALOG ON CATALOG c360_bank FROM `<sp_card_analyst>`
    -> OK
DELETE FROM c360_bank.card_offer_analysis.entitlements WHERE principal = '<sp_card_analyst>'
    -> OK (1 rows)
SHOW GRANTS `<sp_card_analyst>` ON CATALOG c360_bank
    -> OK (1 rows)
SHOW GRANTS `<sp_card_analyst>` ON SCHEMA c360_bank.card_offer_analysis
    -> OK (1 rows)
SHOW GRANTS `<sp_card_analyst>` ON TABLE c360_bank.card_offer_analysis.customer_profile
    -> OK (1 rows)
SHOW GRANTS `<sp_card_analyst>` ON TABLE c360_bank.card_offer_analysis.silver_customer
    -> OK (1 rows)
DROP TABLE IF EXISTS c360_bank.card_offer_analysis.access_probe_emails
    -> OK
DROP TABLE IF EXISTS c360_bank.card_offer_analysis.access_probe_restricted
    -> OK
```
Results per persona (counts and statuses only):

- **P0_NO_ENTITLEMENT**: customer_profile {"rows": 0, "regions": {}, "email_masked": 0, "birth_date_null": 0, "income_null": 0, "credit_score_null": 0}; offer_detail {"n": 0, "regions": 0, "age_masked": null}; gold_campaign_summary {"n": 57}; join on masked email {"matches": 0}; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS (response 20880 chars); access_probe_restricted ERROR INSUFFICIENT_PERMISSIONS (response 22978 chars)
- **P1_EXECUTIVE**: customer_profile {"rows": 300000, "regions": {"Durham-Orange-Chatham": 79517, "East Wake-Johnston": 37056, "North Wake": 54798, "Southwest Wake": 85998, "Triangle Cent; offer_detail {"n": 379950, "regions": 6, "age_masked": 379950}; gold_campaign_summary {"n": 57}; join on masked email {"matches": 0}; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS (response 23538 chars); access_probe_restricted ERROR INSUFFICIENT_PERMISSIONS (response 21035 chars)
- **P2_REGIONAL_ANALYST**: customer_profile {"rows": 85998, "regions": {"Southwest Wake": 85998}, "email_masked": 85998, "birth_date_null": 85998, "income_null": 85998, "credit_score_null": 8599; offer_detail {"n": 72260, "regions": 1, "age_masked": 72260}; gold_campaign_summary {"n": 57}; join on masked email {"matches": 0}; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS (response 20880 chars); access_probe_restricted ERROR INSUFFICIENT_PERMISSIONS (response 21035 chars)
- **P3_FAIR_LENDING**: customer_profile {"rows": 300000, "regions": {"Durham-Orange-Chatham": 79517, "East Wake-Johnston": 37056, "North Wake": 54798, "Southwest Wake": 85998, "Triangle Cent; offer_detail {"n": 379950, "regions": 6, "age_masked": 0}; gold_campaign_summary {"n": 57}; join on masked email {"matches": 3}; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS (response 21027 chars); access_probe_restricted ERROR INSUFFICIENT_PERMISSIONS (response 21035 chars)
- **PROBE_GRANTED**: customer_profile {"rows": 300000, "regions": {"Durham-Orange-Chatham": 79517, "East Wake-Johnston": 37056, "North Wake": 54798, "Southwest Wake": 85998, "Triangle Cent; offer_detail {"n": 379950, "regions": 6, "age_masked": 0}; gold_campaign_summary {"n": 57}; join on masked email {"matches": 3}; silver_customer (protected) ERROR INSUFFICIENT_PERMISSIONS (response 21027 chars); access_probe_restricted {"n": 1}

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
