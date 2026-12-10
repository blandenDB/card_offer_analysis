# Decisions

[YOUR WORDS] Rewrite every entry below in your own words.

## D1 (2026-12-09): Workspace and catalog
- **Decision:** Reuse my existing FEVM workspace (CLI profile `febar`) and the `c360_bank` catalog, with a new schema `card_offer_analysis`.
- **Options considered:** reuse the existing workspace; provision a new FEVM workspace.
- **Why:** [YOUR WORDS]

## D2 (2026-12-09): Repository
- **Decision:** Public GitHub repo owned by `blandenDB`.
- **Options considered:** public repo under `blandenDB`; private repo under my EMU account connected through the submission form.
- **Why:** [YOUR WORDS]

## D3 (2026-12-09): Campaign calendar
- **Decision:** 19 quarterly campaigns on calendar quarters, Q1 2022 to Q3 2026 (ending 2026-09-30). 5%+ spikes happen most in Q2 (April to June) and Q1, less often in Q3 and Q4.
- **Options considered:** calendar quarters; a campaign window that runs past quarter end.
- **Why:** [YOUR WORDS]

## D4 (2026-12-09): Two separate targets
- **Decision:** "5% acceptance threshold" means a cohort's acceptance rate in one campaign (3% is breakeven). "Board target: +8% new cards by year 3" means growth in total new Gold cards.
- **Options considered:** one combined 5% target; two named targets.
- **Why:** [YOUR WORDS]

## D5 (2026-12-09): Source system names
- **Decision:** Customer master (ECIF), core deposit system, digital channel, campaign tool. No commercial product names.
- **Options considered:** the real product names; generic labels.
- **Why:** [YOUR WORDS]

## D6 (2026-12-09): Offer-level response data
- **Decision:** The campaign tool holds one row per offer sent (customer, offer variant, channel, accepted yes or no), not only the vendor's cohort summary.
- **Options considered:** offer-level file; vendor cohort summary only.
- **Why:** [YOUR WORDS]

## D7 (2026-12-09): Public price data to test the cost-of-living claim
- **Decision:** Join the public BLS food-at-home price series (South region) to the campaign data so the cost-of-living explanation can be tested, not just planted. Gas prices were dropped (see D10).
- **Options considered:** synthetic bank data only; add public CPI and gas price series; grocery prices only.
- **Why:** [YOUR WORDS]

## D8 (2026-12-09): Age and fair lending
- **Decision:** Age group is used for reporting only, never as a model feature or a targeting rule.
- **Options considered:** use age in scoring; reporting only; drop age.
- **Why:** [YOUR WORDS]

## D9 (2026-12-09): AI approach
- **Decision:** Both. ML: a propensity model per Gold offer (Gas and Groceries, Travel and Dining). GenAI: a drafted quarterly campaign write-up that the analyst edits and approves.
- **Options considered:** ML only; GenAI only; both.
- **Why:** [YOUR WORDS]

## D10 (2026-12-09): Cost-of-living story is grocery-led
- **Decision:** The story is grocery price pressure (food-at-home prices in the South rose 27.8% from January 2021 to October 2026). Gas prices are removed from the story and the data.
- **Options considered:** two-phase (2022 gas peak, then grocery inflation); grocery-led with gas kept as a failed check; grocery-led with gas removed; all-items CPI only.
- **Why:** [YOUR WORDS] (regional gas prices peaked in 2022 and fell every year after, so they do not track a trend that rose every year)

## D11 (2026-12-09): Value-case numbers
- **Decision:** $333 per accepted card (from the 3% breakeven: $200K / 600 cards); 5 analysts spend up to 3 weeks per quarter on vendor write-ups ($120K/yr saving at two thirds less). The vendor analytics fee row is dropped; buy vs build stays qualitative.
- **Options considered:** keep, replace or drop each assumed number.
- **Why:** [YOUR WORDS]

## Build design (2026-12-09) [REWRITE IN YOUR WORDS]
All chosen as option A. Format: decision; alternative rejected; why.

- **D12 Ingestion:** quarterly files in a UC volume, read with Auto Loader. Not: Lakeflow Connect from a stand-in database. Why: matches the SFTP file story; file-level evidence; fast.
- **D13 Sources:** all sources in USE_CASE.md (ECIF, core deposit, digital, campaign tool, vendor report, public grocery prices). Not: drop digital and vendor report. Why: ECIF + core deposit shows conforming; vendor vs bank comparison is the buy vs build story.
- **D14 Planted data issues:** duplicate ECIF parties; padded text vs numeric customer key; re-sent response file; offer codes renamed in 2024; responses for unknown offers or before send; city spelling variants. Not: only the first three. Why: every pipeline stage has real work. Details in DATA_DESIGN.md.
- **D15 Acceptance pattern:** grocery inflation drives hidden cash-flow strain that shows in deposit data; strain + segment + season drive acceptance; price link reported only as "consistent with". Not: plant a rising suburban trend and correlate it. Why: avoids a circular test.
- **D16 Data quality:** fail on structural breaks; quarantine unmatched keys, unknown codes and bad responses; warn on city spelling and missing income or credit score; dedupe duplicates and re-sent files. Not: quarantine and warn only. Why: [YOUR WORDS]
- **D17 Personas:** cdo_exec (gold and approved write-ups), card_analytics (silver and gold, PII masked, age group visible), campaign_ops (approved target list, opt-outs filtered); age and date of birth tagged fair_lending = protected. Not: two groups, masks only. Why: [YOUR WORDS]
- **D18 Access test identity:** dedicated service principal sp_card_analyst in card_analytics. Not: the app's service principal. Why: keeps "what an analyst sees" separate from app least privilege.
- **D19 Lakebase:** synced tables for reads; native Postgres tables for analyst decisions; a job task merges decisions back into UC and builds the next target list. Not: one upsert job. Why: keeps human edits and closes the loop.
- **D20 Intelligent step:** logistic regression per offer, registered in UC, with 3 reason codes per customer; ai_query drafts the quarterly write-up from aggregates only. Not: gradient-boosted trees. Why: explainable for fair lending.
- **D21 AI evaluation:** EVAL_PROTOCOL.md measures for ML; deterministic number check plus LLM judge for the write-up; 10-question Genie benchmark. Not: human rubric only. Why: repeatable text evidence.
- **D22 Evaluation protocol:** time split (train 2022-2025, test Q1-Q3 2026), dashboard-style baseline, top 25% acceptance as the main measure, point-in-time features, written no-claim rules. Not: top 10%. Why: [YOUR WORDS]
- **D23 App:** Streamlit, 4 screens (campaign trends, cohort explorer, target profiles, quarterly write-up) plus a Genie chat panel. Not: FastAPI + React. Why: [YOUR WORDS]
- **D24 Trigger:** file arrival on the landing volume; evidence runs started manually. Not: quarterly schedule or manual only. Why: matches "the quarterly file lands".

## D25 (2026-12-09): Data quality rule actions [REWRITE IN YOUR WORDS]
- **Decision:** as recommended. Fail: R1 business key present in every bronze row, R2 no empty file named in a manifest. Drop to quarantine with a reason: R8 account CIF matches no party, R9 balance for an untrusted account, R11 digital row for an unknown customer, R13 unknown offer code, R14 offer for an unknown customer, R16 response for an offer that does not exist, R17 response before the offer drop. Warn: R3 income, R4 credit score, R5 city, R6 ZIP, R10 ledger balance, R12 late digital period, R15 drop date outside the quarter, R19 response status, R20 vendor rate arithmetic, R21 missing CPI month, R22 manifest reconciliation. Dedupe: R7 duplicate parties, R18 re-sent response file.
- **Options considered:** drop, warn or fail for each rule.
- **Why:** [YOUR WORDS]

## D26 (2026-12-09): Governance personas and rules [REWRITE IN YOUR WORDS]
- **Decision:** four personas stored as rows in `entitlements`: P1 Executive (CDO, EVP; all regions; no contact or sensitive fields), P2 Regional analyst (one banking region; no contact or sensitive fields), P3 Fair-lending analyst (all regions; all fields), P4 Campaign operations (target list only; contact fields, no sensitive fields; opted-out customers removed). Regional analysts may read bank-wide aggregate gold tables. Executives do not see contact fields. Policies sit on two consumption tables (`customer_profile`, `offer_detail`) that nothing downstream reads.
- **Options considered:** 3 or 4 personas; aggregates limited to region or bank-wide; contact fields for executives or not.
- **Why:** [YOUR WORDS]

## D27 (2026-12-10): Minimum cohort size for target profiles [REWRITE IN YOUR WORDS]
- **Decision:** a cohort is shown, explained and proposed as a target profile only with at least 200 eligible customers (the same floor as C4) and a known geography. The model and its evaluation are unchanged. (100 was tried and set back to 200 the same day.)
- **Options considered:** no minimum; 100; 200 (matches the C4 offer floor). In this data 100 and 200 select the same top 20.
- **Why:** [YOUR WORDS]

## D28 (2026-12-10): Lakebase operational design [REWRITE IN YOUR WORDS]
- **Decision:** hybrid (as D19). Synced tables (read-only copies of gold) for cohort scores, campaign summary, cohort history and write-up drafts; native Postgres tables for the human-owned columns: target profile (status PROPOSED, APPROVED, REJECTED or ON_HOLD; owner; notes; due date) and quarterly write-up review (status DRAFT, APPROVED or CHANGES_REQUESTED; reviewer; edited text; notes); a change-history table written by a trigger. A job inserts only missing business keys, so refreshes never touch human columns. Only cohort-level data goes to Lakebase (Unity Catalog row filters and masks do not follow data into Postgres). **Due date = 14 days after the profile is first proposed.**
- **Options considered:** hybrid vs one upserted table per record; due date 14 days before the campaign drop (2026-09-17 for Q4 2026, before the data's as-of date), 14 days after proposal, or blank.
- **Why:** [YOUR WORDS]
