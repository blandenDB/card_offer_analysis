# Evaluation Protocol

**Written 2026-12-09, before any data was generated or any result produced.** Any later change is added as a dated note at the end; the original text and all earlier results stay.

The bank data is synthetic and its patterns are planted (see DATA_DESIGN.md). A result here shows the method finds structure of this kind, not that the pattern exists at a real bank.

## 1. Data split (by time)
- **Train:** campaigns Q1 2022 to Q4 2025 (16 campaigns).
- **Test (held out):** campaigns Q1 2026 to Q3 2026 (3 campaigns). Never used for training, tuning or feature choice.
- **Tuning:** regularisation chosen by time-based validation inside train (fit on campaigns up to Q4 2024, validate on 2025).
- Outcomes exist only for customers who received an offer, so every measure ranks within offered customers.

## 2. Timing rule (point in time)
For an offer in campaign quarter Q, features may use only:
- the deposit snapshot at the end of quarter Q-1, and digital activity up to the end of Q-1;
- grocery price data for months at least 2 months before the campaign start (BLS publication lag);
- responses from campaigns that closed before Q started.

A test in the feature build fails the run if any feature date is on or after the campaign start. **Age and date of birth are never features** (reporting only).

## 3. Baselines
- **B1 (main baseline):** score = the cohort's acceptance rate for the same offer over the previous 4 campaigns. Cohort = geography type × income band × credit tier. If a cohort has fewer than 50 offers, use the overall rate. This is what an analyst could do with a good dashboard.
- **B0 (floor):** random ranking (expected about 3%, the breakeven rate).

## 4. Claims, measures and what means no claim
| ID | Claim | Measure (on test campaigns) | Claim only if | Otherwise |
|---|---|---|---|---|
| C1 (main) | The model ranks offers better than the dashboard baseline | Acceptance rate in the top 25% by model score minus the same for B1; bootstrap 95% CI, 1,000 resamples of offers; per offer and pooled | CI lower bound > 0 **and** model top 25% rate ≥ 5% | "No improvement over the baseline" |
| C2 | Deposit cash-flow strain predicts Gas and Groceries acceptance beyond segment | Test AUC of segment + strain model minus segment-only model | Gain ≥ 0.01 | "No strain effect shown" |
| C3 | The suburban shift is consistent with grocery inflation | Spearman correlation over 19 campaigns: grocery price change (year on year, lagged 2 months) vs suburban middle-income Gas and Groceries acceptance | rho ≥ 0.5, worded "consistent with", never "caused by" | "Not consistent with grocery prices" |
| C4 | Cohorts above the 5% threshold can be identified | Count of cohorts (geography type × income band × credit tier × offer) with ≥ 200 test offers and acceptance ≥ 5% | Descriptive; no threshold | n/a |

Secondary measures reported for every model: AUC, acceptance in the top 10%, and calibration (predicted vs actual rate by decile).

## 5. Fair-lending check (reported, not a claim)
Share of each age group landing in the model's top 25%, divided by the highest group's share. Any ratio below 0.8 is flagged in the results and discussed; age is never used to fix it.

## 6. GenAI quarterly write-up
- Drafted for the 3 test campaigns from a facts table only (aggregates, no customer rows).
- **Number check (deterministic):** every number in the draft must appear in its facts table (after rounding). Pass = 100% of numbers found.
- **LLM judge:** faithfulness and completeness, 1 to 5, using a judge model from a different family than the writer. Pass = both ≥ 4 on all 3 drafts.

## 7. Genie
10 benchmark questions with expected answers, written before the space is built (src/genie/benchmarks). Pass = 8 of 10 correct.

## 8. Rules
- Fixed random seeds; one scored run on the test campaigns. If code changes after that run, the new result is added with a dated note and the first result stays.
- All results are written to `ml_eval_results` and committed as text evidence.

## Change notes
- **2026-12-09 (before any model was trained or any result produced; the test campaigns 2026Q2 and 2026Q3 were still held back).** Agreed with the domain owner:
  1. **Judges (section 6):** the 1 to 5 faithfulness and completeness judge and the number check stay exactly as written and remain the pass rule. Added: three MLflow `Guidelines` judges (grounded in the given facts; actionable next step; no invented people, amounts, dates or documents), judge model `databricks-gpt-5-5` (writer `databricks-claude-sonnet-5-5`). They are reported next to the section 6 result, not instead of it.
  2. **New GenAI output:** explanations for the top 20 cohorts for the next campaign (2026Q4). Evaluated by the three `Guidelines` judges and the number check. Pass = every judge passes on at least 18 of 20.
  3. **C3 cohort defined:** "suburban middle-income" = geography type Suburban or Exurban AND income band 50K_100K or 100K_200K, all credit tiers (the bank's hypothesis as stated in USE_CASE.md, not the planted cohort). The measure stays year-on-year grocery price change, lagged 2 months. No other price measure is added: the author of this protocol also designed the data, so a level-based measure chosen now would be fitted to the planted mechanism.
  4. **C4:** unchanged. Before the run, only offer counts per cell are checked, never rates.
  5. **C1 uncertainty:** the offer-level bootstrap stays the claim rule. A customer-clustered bootstrap (resample customers, keep all their test offers) is reported next to it as a sensitivity check, because one customer can receive offers in several test campaigns.
  6. **Test data:** 2026Q2 and 2026Q3 are released from the holdback before the run (job `card_offer_release_holdback`), so the test set is the three campaigns written in section 1.
- **2026-12-10 (before any GenAI output was produced).** In a 5-row endpoint test, `databricks-claude-sonnet-5-5` rejected structured JSON output (`responseFormat`) and `databricks-gpt-5-5` rejected the `temperature` parameter. Agreed: the writer is **`databricks-claude-sonnet-4-6`** (structured output, temperature 0); the judge stays **`databricks-gpt-5-5`** (a different family) at its default temperature. If an MLflow judge call fails on temperature, the fallback judge is `databricks-gpt-5-2` (still a different family from the writer), and that is recorded with the results. Pass rules are unchanged.
- **2026-12-10 (after GenAI iteration 1, before iteration 2).** Iteration 1 showed that the `grounded` judge as worded ("every claim can be found in the facts") fails any recommendation, which conflicts with the `actionable` judge. Agreed: the original `grounded` judge stays and is reported for both iterations; an added judge **`grounded_facts`** ("every factual statement and number comes from the facts; recommendations are allowed if presented as recommendations and based on stated facts") is reported next to it. No judge is removed or loosened, and pass rules are unchanged. Iteration 1 outputs are kept in `genai_writeup_v1` and `genai_cohort_explanations_v1`.
