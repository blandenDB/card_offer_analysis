# Use Case: Gold Card Offer Analysis, Arkterus Bank

**Two targets, never mixed up:** the **5% acceptance threshold** is a cohort's acceptance rate in one quarterly campaign (3% is breakeven). The **board target, +8% new cards by year 3,** is growth in total new Gold cards per year.

## 1. Outcome
Arkterus Bank leverages its internal data to define and optimize Gold card target profiles, driving campaign acceptance from the ~3% breakeven baseline to or above the 5% target threshold, while providing transparent cohort reporting for board oversight.

## 2. The problem in the customer's words
"We pay a vendor $200k/quarter for high-level reports that lack actionable insight. Our Q2 2026 report showed 21.5% acceptance among middle/upper-middle suburban households, but we can't determine why or verify it. Campaigns exceed our 5% target mainly in Q1 and Q2 in suburban areas. At our 3% breakeven baseline, we can't slice the data ourselves."

**Quantified pain:** 19 campaigns × $200,000 = **$3.8M** spent since Q1 2022 at a ~3% average (breakeven), with no bank-owned insight into which cohorts cleared 5%.

## 3. Why now
The bank faces an unexplainable performance signal alongside mounting strategic and regulatory demands:
1. **Unexplained signal:** acceptance within a suburban cohort surged from 7.5% in 2022 to 21.5% in Q2 2026, driven by a suspected spend shift from Travel and Dining toward Gas and Groceries. Grocery prices in the South rose 27.8% from January 2021 to October 2026 [S1]; gas prices fell after 2022, so grocery prices are the hypothesis to test.
2. **Board mandate and strategy:** under board pressure to achieve +8% new cards by year 3, leadership is evaluating whether to continue relying on a black-box vendor model or build internal analytics capabilities on bank-owned data.
3. **Fair lending and compliance:** under ECOA / Regulation B, age is a prohibited basis [S2], so this build uses age for reporting only. FCRA regulations mandate firm offers, opt-out notices, and 3-year retention of selection criteria from the offer date [S3]. Transitioning from external vendor logic to internal Unity Catalog governance ensures full model explainability and compliance lineage.
4. **Competitive landscape:** food, grocery and restaurant spend accounted for over 20% of US card volume in 2024 [S4].

## 4. Personas
**Chief Data Officer (executive sponsor).** Reports quarterly to the CEO and COO on acceptance trends. Currently relies on one-dimensional vendor cohort views, but needs to explain to the executive committee which cohorts clear 5%, why, and what to target next. **KPIs:** campaign acceptance rate versus the 5% threshold, and campaign ROI.

**EVP - Data Analytics (domain owner).** His team spends most of each quarter writing commentary on the vendor report and building rough dashboards that map bank data to vendor trends. **KPIs:** time from campaign close to insight, and the share of cohorts the team can analyse on its own data.

## 5. Today vs tomorrow
| Dimension | Today (current state) | Tomorrow (target state) |
|---|---|---|
| Targeting | Relies on the vendor's proprietary model, delivered via quarterly SFTP file transfer | Bank directly scores internal customer data per offer; analysts review and approve target profiles |
| Insight depth | Restricted to single-dimensional analysis (e.g., city, income, or age independently) | Multi-dimensional analysis (e.g., region × income × offer type) with interactive drill-down |
| Time to insight | Requires weeks of manual write-ups after the vendor report arrives | Automated dashboards, natural-language Genie queries, and draft write-ups when the response file lands |
| Governance and trust | Data exported via SFTP with no end-to-end lineage; targeting logic remains a black box | Full Unity Catalog governance, protected attribute tagging, and traceable target lists for auditing |

## 6. Value drivers and baseline parameters
Baseline parameters: 20,000 targeted offers per quarterly campaign ($200,000 cost per campaign); 3% acceptance rate baseline (600 cards per campaign, breakeven value of ~$333 per card).

| Value driver | Current baseline | Expected change | Key assumptions | Est. value / yr |
|---|---|---|---|---|
| Increased offer acceptance | 3% (600 cards per campaign) | 5% (1,000 cards per campaign; +400 cards) | Same 20,000 offers per quarter; card value ~$333 ($195 fee + 16.99-24.99% APR interest) | $533K |
| Board growth mandate | 2,325 cards (2025) | 2,511 by year 3 (+8%); ~4,000 a year at 5% | 20,000 offers per quarter | Target met |
| Analyst productivity gains | 5 analysts × 3 weeks per quarter (60 weeks a year) | 66% reduction in write-up time | Automated dashboards and draft write-ups; $3,000 loaded cost per analyst-week | $120K |

## 7. Data sources and environment assessment
| Source system | Table | Volume (generated data) | Data quality and complexity issues |
|---|---|---|---|
| Customer master (ECIF) | customer_party | 300K customers (419K party rows) | ~3% duplicate parties; inconsistent city formatting (e.g., "Fuquay Varina" vs "Fuquay-Varina") |
| Core deposit system | deposit_account, quarterly balance snapshot | ~476K accounts; 9.06M snapshots (2021-2026) | Customer keys named and padded differently from ECIF |
| Digital channels | quarterly digital activity | 4.17M rows | Late-arriving records; a subset of customers lack digital identifiers |
| Campaign management tool | offer sent, offer response | 380K offers (20K × 19 campaigns) | Offer codes renamed across campaigns; re-sent quarterly files create duplicate records |
| Vendor external report | cohort acceptance summary | ~285 rows (about 15 per campaign) | Cohort definitions and labels do not match internal bank segments |
| Reference tables | branch and zip-to-region map | 18 branches, 11 cities | ZIP code-to-region mappings modified over time |
| Public economic data | BLS CPI-U South, food at home (CUUR0300SAF11) | ~70 monthly rows (2021-2026) | Monthly versus quarterly grain; broader regional footprint than the bank's |

## 8. How the six stages serve the story
- **Lakeflow:** ingests quarterly campaign files from all source systems alongside public economic datasets into bronze, silver, and gold layers. It automatically deduplicates re-sent files and enforces data quality rules, eliminating manual mapping to vendor reporting.
- **Unity Catalog:** enforces governance over sensitive customer PII and fair-lending attributes through tagging, data masking, and fine-grained access controls, restricting age data to reporting purposes while providing end-to-end lineage from raw ingestion to downstream cohort metrics.
- **Machine learning:** deploys propensity models for each Gold card offer (Gas and Groceries vs. Travel and Dining) to score customers for upcoming campaigns. It evaluates whether external economic trends, such as grocery inflation, drive cohort performance shifts, replacing black-box vendor models with explainable internal analytics.
- **GenAI:** automates quarterly campaign write-ups by generating initial narrative summaries directly from gold metrics tables and model outputs. Analysts edit and approve the content; it is designed to reduce manual reporting time once drafts pass review.
- **Lakebase:** serves the latest cohort scores (synced each quarter) to the application and stores analyst-approved target profiles, establishing a structured repository for the next campaign's execution files.
- **Genie:** provides natural-language querying so executive leadership and analysts can run self-service ad-hoc analysis (e.g., suburban cohorts exceeding the 5% threshold for a specific offer) without writing SQL.
- **Application layer:** delivers an integrated interface with dynamic cohort breakdown views, AI-assisted write-ups, and target profile approval workflows.

## 9. What we will NOT build
Offer fulfilment (the vendor keeps sending mail, email and mobile offers); credit decisioning, underwriting or account opening; real-time scoring (the cycle is quarterly); real bureau data, real customers, or production security hardening.

## Sources (public)
- [S1] BLS CPI-U South, food at home (CUUR0300SAF11): 249.764 (Jan 2021) to 319.208 (Oct 2026). https://fred.stlouisfed.org/series/CUUR0300SAF11
- [S2] Regulation B, 12 CFR 1002 (age is a prohibited basis). https://www.consumerfinance.gov/rules-policy/regulations/1002/
- [S3] FCRA 15 U.S.C. 1681b(c), 1681m(d); 12 CFR 1022.54. https://www.consumerfinance.gov/rules-policy/regulations/1022/54/
- [S4] CFPB Consumer Credit Card Market report (2025). https://www.consumerfinance.gov/data-research/research-reports/

## Change notes
- 2026-12-09: Data design set digital activity to quarterly rows and the vendor report to ~15 rows per campaign (both were assumptions).
- 2026-12-10: Rewritten in the author's words. Volumes from the generated data (P01); board baseline from 2025 data (2,325, was ~2,400); grocery wording aligned with C3 (no claim); unsourced competitor launches removed.
