# Use Case: Gold Card Offer Analysis, Arkterus Bank

> DRAFT. Every section is [YOUR WORDS]: rewrite it yourself. Numbers marked [ASSUMPTION] are mine to replace; facts marked [CHECK] need a source.

**Two targets, never mixed up:**
- **5% acceptance threshold:** a cohort's acceptance rate in one quarterly campaign. 3% is breakeven.
- **Board target, +8% new cards by year 3:** growth in total new Gold cards per year.

## 1. One-line outcome [YOUR WORDS]
Arkterus Bank picks its own Gold card targets from its own data, moving campaign acceptance from about **3% (breakeven) to the 5% acceptance threshold or more**, and can show the board which cohorts drive it.

## 2. The problem, in the customer's words [YOUR WORDS]
"Every quarter we send our customer and deposit data to a vendor, pay $200,000, and get back a high-level report. Our Q2 2026 report showed 21.5% acceptance among middle and upper middle class suburban households, and we cannot tell why or check it. Campaigns clear 5% most often in Q2 (April to June) and Q1 (January to March), sometimes in Q3 and Q4, mostly in the suburbs. At our 3% baseline we only break even, and we cannot slice the results ourselves."

**Quantified pain:** 19 campaigns × $200,000 = **$3.8M** spent since Q1 2022 at a ~3% average (breakeven), with no bank-owned insight into which cohorts cleared 5%.

## 3. Why now [YOUR WORDS]
1. **A signal they cannot explain.** A suburban cohort went from 7.5% (2022) to 21.5% (Q2 2026), with a suspected shift from Travel and Dining toward Gas and Groceries. Public data supports the grocery half: food-at-home prices in the South rose **27.8%** from January 2021 to October 2026 [S1]. The test uses grocery prices only; regional gas prices peaked in 2022 and fell every year after, so they do not track the trend.
2. **Board pressure and buy vs build.** The board wants **+8% new cards by year 3**; the bank is reviewing whether to keep paying for a black-box vendor model or build on its own data.
3. **Fair lending and prescreen rules.** Age is a prohibited basis under ECOA / Regulation B, and examiners review prescreened offers and the criteria used to pick recipients [S2]. FCRA requires a firm offer, an opt-out notice, and keeping the selection criteria for **3 years** from the offer date [S3]. Today that targeting logic sits with the vendor. Age is used for reporting only, never for scoring.
4. **Competition for everyday spend.** In late 2026 two national grocery chains launched co-branded cards (one with 3% on gas) and an East Coast regional bank raised its no-fee card to 3x groceries and 2x gas [CHECK: sources held outside the repo]. Food, grocery and restaurant spend was over a fifth of US card spend in 2024 [S4].

## 4. Personas [YOUR WORDS]
**Chief Data Officer (executive sponsor).** Reports quarterly to the CEO and COO on acceptance trends. Today she can only repeat the vendor's one-dimensional cohort view. Must tell the committee: which cohorts clear 5%, why, and what we target next. **KPI:** campaign acceptance rate vs the 5% threshold, and campaign ROI.

**EVP - Data Analytics (domain owner).** His team spends most of each quarter writing commentary on the vendor report and building rough dashboards that map bank data to vendor trends. **KPI:** time from campaign close to insight, and the share of cohorts the team can analyse on its own data.

## 5. Today vs tomorrow [YOUR WORDS]
| | Today | Tomorrow |
|---|---|---|
| Targeting | Vendor's proprietary model on a quarterly SFTP file | Bank scores its own customers per offer; analysts approve target profiles |
| Insight depth | One dimension at a time (city, or income, or age) | Two and three dimensions (region × income × offer) with drill-down |
| Time to insight | Weeks of write-ups after the vendor report | Dashboard, Genie answers and a drafted write-up the day the response file lands |
| Trust | Data leaves by SFTP; no lineage; targeting not explainable | Governed in Unity Catalog with lineage; protected attributes tagged; every target list traceable |

## 6. Value hypothesis [YOUR WORDS]
Base: 20,000 offers per quarterly campaign, $200,000 per campaign, 3% acceptance = breakeven.

| Value driver | Current baseline | Expected change | Assumption | Illustrative value / yr |
|---|---|---|---|---|
| More accepted cards at the same spend | 3% = 600 cards per campaign | 5% = 1,000 (+400) | Each card worth **$333** = $200K ÷ 600 at breakeven; cross-check: $195 fee + interest at 16.99-24.99% APR [ASSUMPTION] | 400 × $333 × 4 = **$533K** |
| Board target: +8% new cards by year 3 | ~2,400 cards / yr | 2,592 by year 3; at 5% acceptance = 4,000 | Same 20,000 offers per quarter [ASSUMPTION] | Target met with headroom |
| Analyst time on vendor write-ups | 5 analysts × up to 3 weeks per quarter = up to 60 weeks / yr | Two thirds less (dashboard + drafted write-up) | $3,000 loaded cost per analyst-week [ASSUMPTION] | 40 weeks × $3K = **$120K** |

## 7. The data [YOUR WORDS for the mess choices]
| Source system | Table | Rows (approx.) | What is messy |
|---|---|---|---|
| Customer master (ECIF) | customer_party | 300K + ~3% duplicate parties [ASSUMPTION] | Duplicate parties for one person; city spelling ("Fuquay Varina" vs "Fuquay-Varina") |
| Core deposit system | deposit_account, quarterly balance snapshot | ~480K accounts; ~11M snapshots 2021-2026 [ASSUMPTION] | Customer key named and padded differently from ECIF |
| Digital channel | monthly digital activity | ~12M [ASSUMPTION] | Late months; customers with no digital ID |
| Campaign tool | offer sent, offer response (one row per offer) | 380K offers (20K × 19); 3-22% accepted | Offer codes renamed between campaigns; re-sent quarterly files create duplicates |
| Vendor report | cohort acceptance summary | ~2K rows | Cohort labels do not match bank segments |
| Reference | branch and zip-to-region map | 18 branches, 11 cities | Zips reassigned to regions over time |
| Public price data | BLS CPI-U South, food at home (CUUR0300SAF11, monthly) | ~70 rows (2021-2026) | Monthly vs quarterly grain; the South region is wider than the bank's footprint |

Bank data is synthetic; grocery price data is public. Which issues we plant, and how, is a separate decision.

## 8. How the six stages serve the story [YOUR WORDS]
- **Lakeflow:** ingests the quarterly files from all sources plus the public grocery price series into bronze, silver and gold, deduplicates re-sent files, and enforces quality rules, so the team no longer hand-maps data to the vendor report.
- **Unity Catalog:** governs customer PII and fair-lending attributes (tags, masks, grants; age for reporting only) and shows lineage from raw file to cohort metric, so every number is traceable.
- **ML:** a propensity model per Gold offer (Gas and Groceries, Travel and Dining) scores customers for the next campaign and tests whether grocery price pressure explains the shift, so the bank stops relying on the vendor's black box.
- **GenAI:** drafts the quarterly campaign write-up from the gold tables and model results, replacing the team's biggest time sink; the analyst edits and approves it.
- **Lakebase:** serves cohort scores to the app and stores the analyst's approved target profiles, which become the next campaign's target file.
- **Genie:** lets the CDO, the EVP and analysts ask "which suburban cohorts cleared 5% on Gas and Groceries in 2026?" in plain English.
- **App:** the dynamic cohort view (over and under 5%), the drafted write-up, and the "approve target profile" action.

## 9. What we will NOT build
- Offer fulfilment (mail, email, mobile sends); the vendor or campaign tool keeps that.
- Credit decisioning, underwriting or card account opening.
- Real-time scoring; this runs quarterly, matching the campaign cycle.
- Real bureau data, real customers or production security hardening.

## Sources (public; verify before use)
- [S1] BLS CPI-U, South, food at home, series CUUR0300SAF11: 249.764 (Jan 2021) to 319.208 (Oct 2026). https://fred.stlouisfed.org/series/CUUR0300SAF11
- [S2] Regulation B, 12 CFR 1002 (age is a prohibited basis), and the CFPB exam manual on prescreened offers. https://www.consumerfinance.gov/rules-policy/regulations/1002/
- [S3] FCRA 15 U.S.C. 1681b(c) and 1681m(d); Regulation V 12 CFR 1022.54 (prescreen opt-out notice). https://www.consumerfinance.gov/rules-policy/regulations/1022/54/
- [S4] CFPB Consumer Credit Card Market report (2025), spend by category. https://www.consumerfinance.gov/data-research/research-reports/

## Change notes
- 2026-12-09: Data design set digital activity to quarterly rows (~4.5M, not ~12M monthly) and the vendor report to ~15 rows per campaign (~285). Both were assumptions.
