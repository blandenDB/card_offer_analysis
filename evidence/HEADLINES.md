# Headline numbers

Every number quoted in README.md, the deck and the role-play comes from this page. Each line names its source file in `evidence/`. Bank data is synthetic; grocery prices are public (BLS).

## Data and pipeline
- 300,000 customers; 19 quarterly campaigns (GLD-2022Q1 to GLD-2026Q3); 380,000 Gold card offers (379,950 valid). [P01, 00]
- 281 source files (1.16 GB); all 26 planted counts recomputed from the files match the answer key. [P01]
- 22 data-quality rules; 149 files reconciled to their manifests, 1 planted break caught (2025Q2 balances, 1,200 rows short). [01]
- Quarantined: 2,400 accounts with no customer, 50 offers with an unknown code, 250 bad responses (150 for missing offers, 100 dated before the offer). 8,973 duplicate customer records merged; 937 re-sent response rows removed. [01, 00]
- A rerun with no new files changes no table (36 of 36 pipeline tables; 58 of 58 for the whole job). [01, 09]

## The finding
- Overall acceptance is near the 3% breakeven: 2.8% across all campaigns; the latest campaign (GLD-2026Q3) 2.5% (494 of 19,998 offers). [00, 09]
- Suburban middle-class households on the Gas and Groceries offer, Q2 campaigns: 7.5% (2022), 12.3%, 16.0%, 18.5%, 21.5% (2026). [00, 08]
- The vendor sends that cohort only 7.0% of offers, and only 42.9% of those are Gas and Groceries. [00]

## Governance
- 4 personas stored as data; a regional analyst sees 85,998 of 300,000 customers (one region); names, emails, addresses, birth dates, exact incomes and credit scores masked unless entitled. [06]
- A non-admin service principal is denied the protected table (INSUFFICIENT_PERMISSIONS), the same as a harmless probe table until only the probe is granted. [06 access test]

## Model (test campaigns 2026Q1 to Q3, rules written before the run)
- Top 25% of offers by the model: 5.89% (5.9% rounded) acceptance vs 5.49% for a dashboard baseline (+0.39 points, 95% CI 0.14 to 0.65). Gas and Groceries: 7.63% vs 6.92%. Overall test acceptance: 3.14% (3.1% rounded). [05]
- No claim for cash-flow strain (AUC gain 0.0069, rule 0.01) or for grocery prices (Spearman -0.57). No age group below 0.8 in the fair-lending check. [05]
- Next campaign (GLD-2026Q4): 106 reportable cohorts, 9 expected at or above 5%, top 8.4%. [05, 07]

## GenAI, Lakebase, Genie, app, orchestration
- GenAI drafts did not pass the evaluation rules in either iteration; invented content fell from 18 to 8 of 20 explanations after one iteration. Drafts stay analyst-reviewed. [05]
- Lakebase: 106 target profiles; a human edit survives every refresh; one history row per changed field. [07]
- Genie: 10 of 10 benchmark questions match after one fix round (7 of 10 before); 5 of 5 extra checks, including refusing personal data. [08]
- App: the same drill-down shows 12 rows to an executive and 3 to a regional analyst. [10]
- One 12-task job; 2 approved profiles produce a 20,000-customer target list for GLD-2026Q4 (0 opted out; model forecast 9.2% average, not a result). Gold, Lakebase, Genie and the app agree on every cross-checked number. [09]

## Value case (assumptions from USE_CASE.md; cards per year from gold_campaign_summary)
- $200,000 per campaign; 3% = breakeven = 600 cards per 20,000 offers, so $333 per card. 3% to 5% = +400 cards per campaign = $533K a year (4 campaigns). [USE_CASE.md]
- Analyst time: 5 analysts, up to 3 weeks a quarter, two thirds less at $3,000 per analyst-week = $120K a year. [USE_CASE.md]
- Gold cards accepted: 2,084 (2022), 2,153 (2023), 2,288 (2024), 2,325 (2025); +8% on 2025 = 2,511 by year 3. [gold_campaign_summary; 09]
- The bank's own numbers match the vendor's report: largest comparable gap in GLD-2026Q3 is 0.04 points. [08]
- Food, grocery and restaurant spend was over 20% of US card volume in 2024. [USE_CASE.md S4, CFPB]
- 19 campaigns × $200,000 = $3.8M spent since Q1 2022. [USE_CASE.md section 2]
- FCRA: prescreened offers are firm offers with an opt-out notice, and the selection criteria are kept for 3 years. [USE_CASE.md S3]
