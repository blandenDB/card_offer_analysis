# 09 Orchestration

Collected 2026-12-10 16:45 UTC. One Lakeflow Job, `card_offer_quarterly` (`resources/job.yml`): 12 tasks with explicit dependencies, `max_concurrent_runs: 1`, queueing on. The model, GenAI drafting and judging tasks are guarded (one scored run; drafts and evaluations skipped when current), so reruns do not change evidence 04 and 05.

**Trigger.** Production design: file arrival on `landing/_drops/` (each delivery writes data files, then manifests, then one marker file last). In this sandbox that trigger fails: the sandbox workspace's storage behind `c360_bank` has no file-events permission (`s3:GetBucketNotification` denied on the location's AWS role). The trigger is kept but PAUSED, and the release job `card_offer_release_holdback` starts the quarterly job (`run_job_task`) right after it writes the drop marker.

## Runs
```
run_id          | trigger      | result  | seconds
----------------+--------------+---------+--------
899412080990363 | ONE_TIME     | FAILED  | 222    
359766425761780 | ONE_TIME     | SUCCESS | 477    
715826815975947 | ONE_TIME     | SUCCESS | 458    
969487604621273 | RUN_JOB_TASK | SUCCESS | 458    
```
- First attempt (899412080990363) failed in `train_score`: my guard ended the script with `SystemExit(0)`, which a serverless Python task reports as a failure. Fixed by a thin wrapper that runs the unchanged implementation file.
- Run 359766425761780: manual, after a full refresh of every pipeline table (clean state; all 56 table counts identical to before).
- Run 715826815975947: manual rerun. Run 969487604621273: started by release run 252863869470446 (SUCCESS), which re-delivered 2026Q3 and wrote the drop marker.

## Tasks (run 359766425761780)
```
task             | depends on           | state   | s   | exit value (last JSON line)                                                                                        
-----------------+----------------------+---------+-----+--------------------------------------------------------------------------------------------------------------------
policies         | -                    | SUCCESS | 12  |                                                                                                                    
refresh_pipeline | policies             | SUCCESS | 122 | error: Please refer to the logs for this pipeline in the pipelines page.                                           
tags             | refresh_pipeline     | SUCCESS | 9   |                                                                                                                    
train_score      | refresh_pipeline     | SUCCESS | 28  | {"skipped": true, "reason": "scored run already exists (EVAL_PROTOCOL section 8); pass --allow_rerun true with a da
cohort_scores    | train_score          | SUCCESS | 30  | {"cohorts_scored": 138, "cohorts_above_5pct": 12, "reportable": 106, "reportable_above_5pct": 9, "min_eligible": 20
genai_drafts     | cohort_scores        | SUCCESS | 48  | {"skipped": true, "reason": "drafts for prompt v2 are current (same top-20 cohorts)"}                              
evaluate_ai      | genai_drafts         | SUCCESS | 19  | {"skipped": true, "reason": "iteration 2 already evaluated"}                                                       
serving_tables   | evaluate_ai          | SUCCESS | 30  | {"serving_tables": {"srv_target_profile": 106, "srv_campaign_summary": 57, "srv_cohort_history": 2330, "srv_writeup
sync_operational | serving_tables       | SUCCESS | 72  | {"synced_tables": {"lb_target_profile_scores": {"created_now": false, "pipeline_id": "655ba75c-da38-467f-b916-d2639
app_tables       | sync_operational     | SUCCESS | 32  | {"profiles_in_gold": 106, "profiles_inserted": 0, "writeups_inserted": 0, "target_profile_by_status": {"APPROVED": 
approvals_to_uc  | app_tables           | SUCCESS | 42  | {"approved_profiles": 2, "target_rows": 20000, "distinct_customers": 20000, "opted_out_in_list": 0, "profiles_in_li
grants           | approvals_to_uc,tags | SUCCESS | 11  | {"principals_granted": 0, "grants": [], "workspace_groups_policy_only": 4}                                         
```
Run 715826815975947: 12 of 12 tasks SUCCESS.
Run 969487604621273: 12 of 12 tasks SUCCESS.

## Reruns are safe
- Run 359766425761780 vs run 715826815975947: 58 tables, **no count changed**.
- Before vs after run 969487604621273 (2026Q3 re-delivered): 58 tables, **no count changed** (Auto Loader skips files it already loaded; target list and Lakebase recomputed to the same values).

## Cross-check after the runs
Gold read from Unity Catalog; Lakebase read from Postgres; Genie asked through the Conversation API; App = the app's own data layer with the user's token.
```
number                              | gold (UC) | Lakebase | Genie result contains it | App  
------------------------------------+-----------+----------+--------------------------+------
GLD-2026Q3 offers                   | 19998     | 19998    | yes                      | 19998
GLD-2026Q3 accepts                  | 494       | 494      | yes                      | 494  
GLD-2026Q3 acceptance %             | 2.5       | 2.5      | yes                      | 2.5  
Reportable cohorts for 2026Q4       | 106       | 106      | n/a                      | 106  
  of which expected >= 5%           | 9         | 9        | n/a                      | 9    
  top expected %                    | 8.4       | 8.4      | n/a                      | 8.4  
Approved target profiles            | 2         | 2        | n/a                      | 2    
Customers on the 2026Q4 target list | 20000     | n/a      | n/a                      | n/a  
```
Result: **all sources agree**. Genie's SQL: `SELECT `offers`, `accepts`, ROUND(try_divide(100 * `accepts`,`offers`), 1) AS `accept_rate_pct` FROM `c360_bank`.`card_offer_analysis`.`gold_campaign_summary` WHERE `campaign_cd` = 'GLD-2026Q3' AND `offer_variant` = 'ALL'`
