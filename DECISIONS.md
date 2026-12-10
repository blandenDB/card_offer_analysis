# Decisions

[YOUR WORDS] Rewrite every entry in your own words. Format: decision; *instead of* (alternatives considered); *why*.

## Use case (2026-12-09)
- **D1 Workspace:** reuse the sandbox workspace (profile `febar`), catalog `c360_bank`, new schema `card_offer_analysis`. *Instead of:* a new workspace. *Why:* [YOUR WORDS]
- **D2 Repository:** public GitHub repo owned by `blandenDB`. *Instead of:* a private EMU repo. *Why:* [YOUR WORDS]
- **D3 Campaign calendar:** 19 quarterly campaigns, Q1 2022 to Q3 2026, on calendar quarters. 5%+ spikes most often in Q2 and Q1, less often in Q3 and Q4. *Instead of:* a window running past quarter end. *Why:* [YOUR WORDS]
- **D4 Two targets:** the 5% acceptance threshold is a cohort's rate in one campaign (3% = breakeven); the board target is +8% new Gold cards by year 3. *Instead of:* one combined 5% target. *Why:* [YOUR WORDS]
- **D5 System names:** customer master (ECIF), core deposit system, digital channel, campaign tool. *Instead of:* commercial product names. *Why:* [YOUR WORDS]
- **D6 Offer-level data:** the campaign tool holds one row per offer sent, not only the vendor's cohort summary. *Instead of:* vendor summary only. *Why:* [YOUR WORDS]
- **D7 Public price data:** join the BLS food-at-home series (South) so the cost-of-living claim can be tested, not just planted. *Instead of:* bank data only; CPI plus gas prices. *Why:* [YOUR WORDS]
- **D8 Age:** reporting only, never a model feature or targeting rule. *Instead of:* age in scoring; dropping age. *Why:* [YOUR WORDS]
- **D9 AI approach:** both: a propensity model per Gold offer, and a GenAI quarterly write-up the analyst edits and approves. *Instead of:* ML only; GenAI only. *Why:* [YOUR WORDS]
- **D10 Grocery-led story:** grocery prices (South food at home +27.8%, Jan 2021 to Oct 2026); gas removed because it peaked in 2022 and fell every year after. *Instead of:* two-phase gas then grocery; all-items CPI. *Why:* [YOUR WORDS]
- **D11 Value numbers:** $333 per accepted card ($200K / 600 cards at breakeven); 5 analysts, up to 3 weeks a quarter on vendor write-ups ($120K/yr at two thirds less); vendor-fee row dropped, buy vs build stays qualitative. *Instead of:* other assumed numbers. *Why:* [YOUR WORDS]

## Build design (2026-12-09, all option A)
- **D12 Ingestion:** quarterly files in a UC volume, read with Auto Loader. *Instead of:* Lakeflow Connect from a stand-in database. *Why:* matches the SFTP file story; file-level evidence.
- **D13 Sources:** every source in USE_CASE.md. *Instead of:* dropping digital and the vendor report. *Why:* ECIF plus core deposit shows conforming; vendor vs bank is the buy vs build story.
- **D14 Planted data issues:** duplicate parties, mismatched customer keys, a re-sent file, renamed offer codes, bad responses, city spelling variants (details in DATA_DESIGN.md). *Instead of:* the first three only. *Why:* every pipeline stage has real work.
- **D15 Acceptance pattern:** grocery inflation drives hidden cash-flow strain visible in deposits; the price link is reported only as "consistent with". *Instead of:* planting a rising trend and correlating it. *Why:* avoids a circular test.
- **D16 Quality tiers:** fail on structural breaks, quarantine untrusted rows, warn on untidy ones, dedupe duplicates. *Instead of:* quarantine and warn only. *Why:* [YOUR WORDS]
- **D17 Personas:** superseded by D26.
- **D18 Access test identity:** a dedicated service principal, `sp_card_analyst`. *Instead of:* the app's service principal. *Why:* keeps "what an analyst sees" separate from app least privilege.
- **D19 Lakebase:** superseded by D28 (same hybrid pattern, detailed).
- **D20 Model:** logistic regression per offer, registered in UC, with reason codes; the write-up uses aggregates only. *Instead of:* gradient-boosted trees. *Why:* explainable for fair lending.
- **D21 AI evaluation:** protocol measures for ML; number check plus LLM judge for GenAI; 10-question Genie benchmark. *Instead of:* a human rubric only. *Why:* repeatable text evidence.
- **D22 Evaluation protocol:** time split, dashboard-style baseline, top 25% as the main measure, point-in-time features, written no-claim rules. *Instead of:* top 10%. *Why:* [YOUR WORDS]
- **D23 App:** Streamlit, 4 screens plus a Genie chat panel. *Instead of:* FastAPI and React. *Why:* [YOUR WORDS]
- **D24 Trigger:** file arrival on the landing volume; evidence runs started by hand. *Instead of:* a schedule; manual only. *Why:* matches "the quarterly file lands".

## Build (2026-12-09 to 2026-12-10)
- **D25 Quality rule actions:** as recommended: 2 fail rules, 7 drop-to-quarantine rules, 11 warn rules, 2 dedupe rules (full list and counts in `evidence/01_pipeline_run.md`). *Instead of:* other drop, warn or fail choices per rule. *Why:* [YOUR WORDS]
- **D26 Personas:** four, stored as rows in `entitlements`: P1 Executive (all regions, no contact or sensitive fields), P2 Regional analyst (one region, same masks), P3 Fair-lending (all regions, all fields), P4 Campaign ops (target list only, contact fields, opt-outs removed). Regional analysts read bank-wide aggregates; policies sit on `customer_profile` and `offer_detail`. *Instead of:* 3 personas; region-limited aggregates; contact fields for executives. *Why:* [YOUR WORDS]
- **D27 Minimum cohort size:** 200 eligible customers and a known geography before a cohort is shown, explained or proposed (same floor as C4; 100 tried and set back). The model is unchanged. *Instead of:* no minimum; 100. *Why:* [YOUR WORDS]
- **D28 Lakebase design:** hybrid: synced read-only copies of gold, native tables for human-owned columns (target profile and write-up review, with allowed statuses), a trigger-written change history; refreshes only insert missing keys. Cohort-level data only, because UC masks do not follow data into Postgres. Due date = 14 days after a profile is proposed (tables in `BUILD_PLAN.md`). *Instead of:* one upserted table; due date before the campaign drop; blank. *Why:* [YOUR WORDS]
- **D29 Genie space:** 15 questions (10 scored against the protocol's 8-of-10 rule, 5 extras including a refusal check), 5 governed tables (`gold_campaign_summary`, `gold_cohort_acceptance`, `gold_vendor_vs_bank`, `offer_detail`, `ml_cohort_scores`); no `customer_profile`, no pipeline tables. *Instead of:* 12 to 15 benchmarks all scored; including customer-level PII tables. *Why:* [YOUR WORDS]
- **D30 App:** Streamlit (as D23); 4 tabs (Campaign results, Cohort explorer, Target profiles, Quarterly write-up) plus an Ask Genie side panel; executives approve or reject, regional analysts propose, hold and add notes, others view only (app-enforced); cohort heat map plus table; light navy and teal theme (teal = 5% or more, amber = 3% to 5%, grey = below 3%). Gold and Genie use the signed-in user's token; Lakebase uses the app's service principal. *Instead of:* analysts also approving; table or bar chart only; left menu; default or dark theme. *Why:* [YOUR WORDS]
- **D31 Trigger:** a completed drop starts the quarterly job: the release step writes data files, manifests, then a marker in `landing/_drops/`, and runs `card_offer_quarterly` (run_job_task). The file-arrival trigger on `landing/_drops/` (the production design, D24) is kept but paused: the sandbox workspace's storage has no file-events permission. Re-delivering 2026Q3 is the live demo (no numbers change). *Instead of:* a quarterly schedule; waiting for the sandbox workspace's admins to fix the role; re-holding 2026Q3 or generating 2026Q4. *Why:* [YOUR WORDS]
