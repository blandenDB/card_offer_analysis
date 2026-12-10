# Gold Card Offer Analysis

**Arkterus Bank picks its own Gold card targets from its own data: the model's top quarter of offers accepted at 5.9% against a 3.1% campaign average, and the next campaign's 20,000-customer list comes from cohorts the bank approved itself.**

## Who it is for
Arkterus Bank (fictional), a regional bank in North Carolina, Banking. Executive sponsor: the Chief Data Officer. Domain owner: the EVP - Data Analytics. **All bank data is synthetic** (300,000 customers, 19 quarterly campaigns from Q1 2022 to Q3 2026, 380,000 offers); the only real data is the public BLS grocery price index. Numbers below come from [evidence/HEADLINES.md](evidence/HEADLINES.md).

## The problem and why now
- **Quarterly spend and vendor dependency:** the bank currently incurs a quarterly expenditure of $200,000 per campaign to transmit customer and deposit data to an external vendor, receiving only a one-dimensional performance report in return.
- **Campaign profitability and acceptance margins:** offer acceptance rates hover near the 3% breakeven baseline (dropping to 2.5% in the latest campaign), resulting in minimal to non-existent campaign profitability.
- **Targeting disconnect and segment signals:** the bank's own data shows a critical disconnect in target allocation: response rates among suburban middle-class households for the "Gas and Groceries" offer surged from 7.5% (Q2 2022) to 21.5% (Q2 2026), yet the vendor allocates only 7% of total campaign offers to this segment.
- **Strategic objectives and compliance mandates:** the board has established a strategic target of +8% new Gold card growth by year 3. Additionally, all prescreened credit offers must maintain full explainability to satisfy regulatory compliance standards (fair lending and FCRA).
- **Competitive threat:** aggressive market competitors are actively launching targeted grocery and gas reward card offerings aimed directly at these same high-value household segments.

## What it delivers
| Outcome for the bank | How it shows up | Proof |
|---|---|---|
| One trusted, reconciled view of six sources | 22 quality rules; 149 files reconciled, 1 planted break caught; 8,973 duplicate customers merged | [01](evidence/01_pipeline_run.md) |
| Each person sees only what they may | Regional analyst sees 85,998 of 300,000 customers; personal fields masked; non-admin denied | [06](evidence/06_governance.md), [access test](evidence/06_governance_access_test.md) |
| Bank-owned targeting that beats a dashboard | Model top 25%: 5.89% vs 5.49% baseline (CI +0.14 to +0.65 pts) | [05](evidence/05_ai_evaluation.md) |
| Cohorts worth targeting next quarter | 9 of 106 cohorts expected at or above 5% for Q4 2026, with reasons | [05](evidence/05_ai_evaluation.md), [07](evidence/07_lakebase.md) |
| Decisions recorded, not emailed | Approve or hold in the app; every change logged in Lakebase | [07](evidence/07_lakebase.md), [10](evidence/10_app.md) |
| Questions answered in plain English | Genie: 10 of 10 benchmark questions correct | [08](evidence/08_genie.md) |
| The next campaign's list | 20,000 customers from 2 approved cohorts, none opted out | [09](evidence/09_orchestration.md) |

## Value (Card Acceptance above the 5% threshold per quarterly campaign)
| Value driver | From the data | Illustrative value | Assumptions |
|---|---|---|---|
| More cards per campaign | 3.14% overall vs 5.89% in the model's top quarter | 3% to 5% on 20,000 offers = +400 cards = **$533K a year** | $333 a card ($200K / 600 at breakeven); 4 campaigns; 20,000 offers fillable at 5% (Q4 list forecast 9.2%, not a result) |
| Board target | 2,325 cards in 2025 | +8% by year 3 = 2,511; 5% on 80,000 offers = 4,000 | 20,000 offers a quarter |
| Analyst time | Drafts exist but failed evaluation | **$120K a year** once drafts pass | 5 analysts, up to 3 weeks a quarter, two thirds less, $3,000 a week |
| Buy vs build | Bank and vendor rates differ by at most 0.04 points | Qualitative | The vendor fee is not split out; no saving claimed |

## How it works
Quarterly files land in a Unity Catalog volume; a Lakeflow pipeline cleans, quarantines and reconciles them into gold; one entitlements table governs every tool; a model per offer scores customers and GenAI drafts write-ups; Lakebase holds decisions; Genie and an app serve the CDO and the EVP; one job runs the quarter.

| Stage | What it does | Files |
|---|---|---|
| Lakeflow | Auto Loader, AUTO CDC, expectations, quarantine, reconciliation, gold | `src/pipeline/` |
| Unity Catalog | Entitlements, row filter, masks, tags, grants, lineage | `src/governance/` |
| ML and GenAI | Logistic regression (MLflow, UC), reason codes; `ai_query`; judges | `src/ai/` |
| Lakebase | Synced cohorts; decisions with history | `src/serve/` |
| Genie | 5 governed tables, 14 benchmarks | `src/genie/` |
| App | Results, cohorts, targets, write-up, Ask Genie | `src/app/` |
| Orchestration | 12-task quarterly job | `resources/job.yml` |

## Decisions and trade-offs
Full list: [DECISIONS.md](DECISIONS.md).
1. We chose an internal, bank-owned propensity model over an external vendor's black-box algorithm because it reduces dependence on the vendor's black box, while establishing full data governance, end-to-end auditability, and compliance-ready explainability for prescreened credit offers.
2. We chose logistic regression with reason codes over gradient-boosted trees because regulatory standards (fair lending and FCRA) require strict model explainability and auditability for prescreened credit card offers.
3. We chose a grocery-led cost-of-living story over a gas-and-grocery one because public gas prices fell after 2022 while acceptance rose.
4. We chose to plant a mechanism (deposit cash-flow strain) over a rising trend because a test of a mechanism can fail honestly, while a planted trend always "works".
5. We chose to write the evaluation rules before any data over judging results afterwards because predefined rules prevent post-hoc bias: a result the bank does not like still gets reported.
6. We chose four personas stored as data over hard-coded rules because access changes become row changes, with no code release, and the same rules apply in every tool.
7. We chose age for reporting only over using it in scoring because using age directly in credit scoring introduces fair lending compliance risks while remaining useful for demographic reporting.
8. We chose to send only cohort-level data to Lakebase over syncing customer rows because Unity Catalog masks do not follow data into Postgres.
9. We chose executives to approve, analysts to propose over shared approval rights because clear decision boundaries maintain operational control and audit accountability for credit card offer targeting strategies.
10. We chose to report "no claim" for cash-flow strain and grocery prices over changing the measures because maintaining consistent measurement integrity ensures compliance and transparent governance when indicators diverge.

## How AI tools were used
- **Tools:** an AI coding agent (Claude Code) working through the Databricks CLI, Declarative Automation Bundles (DABs), the Databricks SDK, the SQL Statement API, MLflow and the Genie API, while also utilizing serving endpoints for writing and judging.
- **Workflow:** using a context file with a clear set of fixed rules, the agent proposed options while I made all final decisions. Every step was fully deployed, executed, and verified prior to proceeding to the next, with all failures logged in [BUILD_LOG.md](BUILD_LOG.md).
- **Ensuring high standards and trust:** evaluation rules were committed prior to viewing results, dated change logs were maintained alongside original records, an independent model family served as the judge, answer keys were verified, and all evidence was programmatically collected rather than manually entered.
- **Iteration story:** initial GenAI drafts hallucinated campaign details and metrics, causing 18 of 20 cohort explanations to fail the strict verification guardrails. Refining the context and prompt constraints reduced failures to 8 of 20. Because the outputs did not fully satisfy automated quality checks, all generated text remains subject to mandatory analyst review.

## Repository layout and how to run
```
FEBAR_CONTEXT.md USE_CASE.md DATA_DESIGN.md BUILD_PLAN.md EVAL_PROTOCOL.md DECISIONS.md BUILD_LOG.md
databricks.yml resources/  src/{data,pipeline,governance,ai,serve,genie,app}/  tools/  evidence/
```
With a CLI profile for your workspace (`--profile <name>` on every command):
1. `databricks bundle validate`, `databricks bundle deploy`
2. `databricks bundle run card_offer_seed`; `python src/serve/00_create_lakebase.py --profile <name>`
3. `databricks bundle run card_offer_governance`
4. `databricks bundle run card_offer_release_holdback --params period=2026Q2` (then `2026Q3`); each starts `card_offer_quarterly`
5. `python src/genie/build_space.py --profile <name>`; `databricks bundle run card_offer_app`
