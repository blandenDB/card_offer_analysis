# Build Plan

All objects live in `c360_bank.card_offer_analysis` (prefix omitted below). Volume `raw` holds `landing/<source>/` (quarterly files), `ref/` and `outbound/`.

## 1. Data flow
```
src/data generator ──> /Volumes/.../raw/landing/{ecif,core_deposit,digital,campaign_offer,
                       campaign_response,vendor_report,cpi_food}/   + raw/ref/
   │ Auto Loader (Lakeflow pipeline card_offer_pipeline)
   v
bronze_* (8) ──> silver_* (6) + quarantine_deposit, quarantine_offer ──> gold_* (5)
   │ job card_offer_quarterly
   ├─> governance_apply: grants, tags, masks, row filter (all layers)
   ├─> train_and_score:  gold_offer_features ──> UC model ──> ml_offer_scores, ml_cohort_scores, ml_eval_results
   ├─> genai_writeup:    gold_campaign_summary + gold_cohort_acceptance ──> genai_writeup (ai_query)
   ├─> lakebase_sync:    synced tables lb_cohort_scores, lb_campaign_summary, lb_writeup
   │                     (native Postgres: app.target_decision, app.writeup_approval)
   └─> approvals_to_uc:  app.target_decision ──MERGE──> target_profile_approved
                         ──> next_campaign_target_list ──> raw/outbound/ file
Genie space "Gold Card Offers" ──reads──> gold_*, ml_cohort_scores, genai_writeup
App card-offer-app ──reads──> Lakebase synced tables; writes app.*; Genie chat panel
```
Every stage reads the previous stage's output; removing one breaks the next.

## 2. Stages
| Stage | For the EVP - Data Analytics | In → Out | Features | Verified by (evidence) |
|---|---|---|---|---|
| Lakeflow | One trusted, deduped view of all sources; no hand mapping | landing files → bronze, silver, quarantine, gold | Serverless SDP in SQL, Auto Loader, expectations, AUTO CDC / dedupe | Update events, row counts, expectation metrics, rerun adds 0 rows (P02, P03) |
| Unity Catalog | Every number traceable; PII and age protected | all tables | Groups, grants, column masks, row filter, governed tags, lineage | Grants, tags and lineage queries (P04); non-admin SP sees masks and filtered rows (P05) |
| ML | Bank-owned scores per offer with reasons | gold_offer_features → ml_* | MLflow, UC model registry, logistic regression, batch scoring | Training run, metrics vs EVAL_PROTOCOL (P06, P07) |
| GenAI | Quarterly write-up drafted, not typed | gold aggregates → genai_writeup | ai_query, MLflow judge | Drafts, number check, judge scores (P08) |
| Lakebase | Fast app reads and saved analyst decisions | ml_cohort_scores, gold → synced tables; app.* → target_profile_approved | Lakebase project, synced tables, native Postgres | Sync status, Postgres row counts, write-back MERGE result (P09) |
| Genie | Ask questions in plain English | gold_*, ml_cohort_scores, genai_writeup | Genie space, instructions, benchmarks | 10 benchmark results (P10) |
| App | See cohorts over 5%, approve targets, edit the write-up, chat | Lakebase + Genie API | Databricks App (Streamlit), app service principal | Deploy status, HTTP checks, write-back round trip (P11) |
| Job | Runs the quarter end to end | all | Lakeflow Job, file arrival trigger | Task run statuses and summaries (P12) |

P01 = data generation summary. Evidence files: `evidence/P01_*.txt` to `P12_*.txt`.

## 3. Tables (grain)
**Bronze** (as landed + `_source_file`, `_load_ts`): `bronze_ecif_party` (party record per file), `bronze_core_deposit_account` (account), `bronze_core_deposit_balance` (account × quarter-end), `bronze_digital_activity` (customer × quarter), `bronze_campaign_offer` (offer sent), `bronze_campaign_response` (response record), `bronze_vendor_report` (campaign × vendor cohort), `bronze_cpi_food` (month). Reference: `ref_offer_code_map`, `ref_branch_zip_region`.

**Silver:** `silver_customer` (customer; deduped, keys conformed, city standardised), `silver_deposit_quarter` (customer × quarter-end; balances, net flow, strain indicators), `silver_digital_quarter` (customer × quarter), `silver_offer` (offer; canonical offer code, accepted flag), `silver_vendor_cohort` (campaign × cohort), `silver_cpi_month` (month). Quarantine: `quarantine_deposit` (unmatched key), `quarantine_offer` (unknown offer or code, response before send).

**Gold (5):** `gold_campaign_summary` (campaign × offer: offers, accepts, rate vs 3% and 5%), `gold_cohort_acceptance` (campaign × offer × cohort; age group for reporting), `gold_offer_features` (offer; point-in-time features + label), `gold_vendor_vs_bank` (campaign × vendor cohort: vendor rate vs bank rate), `gold_price_context` (campaign: lagged grocery price change).

**Outputs:** `ml_offer_scores` (customer × offer for Q4 2026, score, 3 reason codes), `ml_cohort_scores` (cohort × offer), `ml_eval_results` (model × measure), `genai_writeup` (campaign: draft, checks, scores), `target_profile_approved` (cohort × offer decision), `next_campaign_target_list` (customer; opt-outs filtered for campaign_ops).

## 4. Bundle
`databricks.yml`: variables `catalog` (c360_bank), `schema` (card_offer_analysis), `warehouse_id` (lookup by name "Serverless Starter Warehouse"), `llm_endpoint` (databricks-claude-sonnet-5-5), `judge_endpoint` (databricks-gpt-5-5), `lakebase_project` (card-offer-lakebase); one target `dev`; host comes from profile `febar`.
`resources/`: `pipeline.yml` (card_offer_pipeline), `jobs.yml` (card_offer_seed, card_offer_quarterly), `app.yml` (card-offer-app), `schema_volume.yml`. Genie space and the Lakebase project are created by idempotent scripts in `src/genie/` and `src/serve/`.

## 5. Orchestration
`card_offer_seed` (manual): generate files → landing. `card_offer_quarterly` (trigger: file arrival on `raw/landing/`; evidence runs started manually): `pipeline_refresh` → `governance_apply` → `train_and_score` → `genai_writeup` → `lakebase_sync` → `approvals_to_uc`. Each task ends with a JSON run summary.

## 6. Time plan (7.5 h)
| Stage | Hours |
|---|---|
| Data generator + DATA_DESIGN.md | 0.75 |
| Lakeflow pipeline + DQ | 1.25 |
| Governance + access test | 0.75 |
| ML + evaluation | 1.0 |
| GenAI write-up | 0.5 |
| Lakebase | 0.75 |
| Genie | 0.5 |
| App | 1.25 |
| Job, evidence, README | 0.75 |

## Change notes
- **2026-12-09:** Volume `raw` replaced by volumes `landing` (source files per system and quarter, `ref/`, `cpi_food/`) and `holdback` (2026Q2 and 2026Q3 for the live new-data demo, plus the generator answer key); `outbound` comes with the target-list step. Added job `card_offer_release_holdback` and evidence file `evidence/00_answer_key.md`.
- **2026-12-09 (pipeline):** silver adds `silver_party` and `silver_deposit_account_latest` / `silver_response_latest` (AUTO CDC targets) and `silver_party_xref` (duplicate party -> surviving customer); one quarantine table per DROP rule source (`quarantine_deposit_account`, `quarantine_deposit_balance`, `quarantine_digital`, `quarantine_offer`, `quarantine_response`) instead of two; `recon_file_control` reconciles every manifest file. Pipeline evidence is `evidence/01_pipeline_run.md`. Manifests renamed to `MANIFEST_<system>_<period>.json` (Spark skips files starting with `_`).
- **2026-12-09 (governance):** added consumption tables `customer_profile` and `offer_detail` (pipeline-defined, with row filter and masks), table `entitlements`, job `card_offer_governance` (policies, pipeline, tags, grants generated from entitlements) and job `card_offer_access_test` (runs as service principal `sp_card_analyst`). Persona groups are workspace-local in this sandbox, so Unity Catalog cannot grant to them; they work in the policy functions and grants go to users and service principals. Evidence: `06_governance.md`, `06_governance_access_test.md`.
- **2026-12-10 (Lakebase):** project `card-offer-lakebase` (branch `production`, endpoint `primary`), database `card_offer`. Synced (snapshot, read-only) from Delta serving tables `srv_*`: `card_offer_analysis.lb_target_profile_scores`, `lb_campaign_summary`, `lb_cohort_history`, `lb_writeup_draft`. Native, schema `app`: `target_profile` (status PROPOSED/APPROVED/REJECTED/ON_HOLD, owner, notes, due date = proposal + 14 days), `writeup_review` (DRAFT/APPROVED/CHANGES_REQUESTED, reviewer, edited text, notes), `change_history` (trigger). Job `card_offer_serve`: serving_tables, synced_tables, app_tables (inserts missing keys only). Evidence `07_lakebase.md`.
- **2026-12-10 (Genie):** space "Gold Card Offers" built by `src/genie/build_space.py` (REST API, serialized definition exported to `src/genie/space.json`), benchmarks in `src/genie/benchmarks.json`, test `tools/run_genie_test.py`, evidence `08_genie.md`.
- **2026-12-10 (app):** `card-offer-app` (Streamlit) in `src/app` (`app.py` UI, `data.py` data layer, `app.yaml` with valueFrom), resource `resources/app.yml` (SQL warehouse CAN_USE, Genie space CAN_RUN, Lakebase postgres CAN_CONNECT_AND_CREATE, user scopes sql and dashboards.genie). Function `f_my_persona()` gives the app the caller's persona. Evidence `10_app.md`.
- **2026-12-10 (orchestration):** job `card_offer_quarterly` (`resources/job.yml`, 12 tasks) replaces the planned 6-task job; the AI tasks are guarded wrappers (`train_score.py`, `genai.py`, `evaluate_genai.py` run the `*_impl.py` files). New last task `approvals_to_uc` builds `target_profile_approved` and `next_campaign_target_list` (row filter `f_target_list_filter`, contact masks; P4 grant) and `outbound/<campaign>/target_list.csv`. Release job starts the quarterly job (D31). Evidence `09_orchestration.md`.
