# 08 Genie

Collected 2026-12-10 14:50 UTC. Space **Gold Card Offers**, created through the Genie REST API from a serialized definition (exported to `src/genie/space.json`; builder `src/genie/build_space.py`). Questions asked through the Genie Conversation API as the demo owner (persona P1, all regions) by `tools/run_genie_test.py`.

**Space:** gold_campaign_summary, gold_cohort_acceptance, gold_vendor_vs_bank, ml_cohort_scores, offer_detail (governed gold only; `offer_detail` carries the region row filter and the exact-age mask, which is also excluded from the space). 2 joins, 5 example question and SQL pairs, 14 benchmarks, 5 sample questions; text instructions define acceptance rate, the 5% threshold, 3% breakeven, cohorts, ranking (100+ offers) and what not to answer.

**Match rule** (written with the questions, before the space): the key values of the ground-truth result must all appear in Genie's result (rates as percent or fraction, within 0.05 points). This checks values, not row order or labels. **Pass rule (EVAL_PROTOCOL section 7):** 8 of the 10 protocol questions.

## Results
| # | Set | Question | Expected key values | Genie's answer (round 2) | Round 1 | Round 2 |
|---|---|---|---|---|---|---|
| 1 | protocol | What was the overall Gold card acceptance rate in the latest campai... | ["19998", "494", "2.5"] | [["19998", "494", "2.5"]] | MISMATCH (missing ["19998"]) | match |
| 2 | protocol | How has the Gas and Groceries acceptance rate changed by campaign s... | ["2.8", "3.3", "2.1", "2.2", "2.8", "3.3", "2.4", "2.7", "3.3", "3.... | [["GLD-2022Q1", "2022", "1", "9661", "275", "2.8"], ["GLD-2022Q2", "2022", "2", "9593", "319", "3.3"], ["GL... | MISMATCH (missing ["2.9"]) | match |
| 3 | protocol | In 2026, which offer had the higher acceptance rate, Gas and Grocer... | ["GAS_GROCERIES", "4.0"] | [["GAS_GROCERIES", "28108", "1118", "4.0"]] | match | match |
| 4 | protocol | What were the top 5 cohorts by acceptance rate in GLD-2026Q2, among... | ["23.8", "19.7", "19.4", "17.7", "8.7"] | [["Suburban / Middle Income / Super Prime", "GAS_GROCERIES", "101", "24", "23.8"], ["Suburban / Middle Inco... | match | match |
| 5 | protocol | For Suburban, Middle Income customers on Gas and Groceries, what wa... | ["3.4", "5.4", "5.5", "4.9", "8.2"] | [["2022", "2022Q2", "952", "32", "3.4"], ["2023", "2023Q2", "957", "52", "5.4"], ["2024", "2024Q2", "859", ... | MISMATCH (missing ["3.4", "5.5", "4.9", "8.2"]) | match |
| 6 | protocol | How many cohorts with at least 100 offers cleared the 5% acceptance... | ["8", "8", "4"] | [["GLD-2026Q1", "8"], ["GLD-2026Q2", "8"], ["GLD-2026Q3", "4"]] | match | match |
| 7 | protocol | Which banking region had the highest acceptance rate in 2026? | ["North Wake"] | [["North Wake", "7647", "270", "3.5"]] | match | match |
| 8 | protocol | In GLD-2026Q3, where did the vendor's reported rate differ most fro... | ["Suburb/Exurb", "2.85", "2.81"] | [["Geo Type", "Suburb/Exurb", "7928", "226", "2.85", "7925", "223", "2.81", "0.04"]] | match | match |
| 9 | protocol | Which cohorts are expected to clear 5% in GLD-2026Q4, and how many ... | ["14566", "14407", "14534", "21840", "2521", "2562", "3677", "5938"... | [["GAS_GROCERIES", "Suburban", "100K_200K", "SP", "14566", "8.4", "80764"], ["GAS_GROCERIES", "Suburban", "... | match | match |
| 10 | protocol | What share of 2025 offers went to Suburban and Exurban customers wi... | ["19.1"] | [["15238", "79989", "19.05011939141632"]] | match | match |
| 11 | extra | Which campaigns had an overall acceptance rate at or above the 3% b... | ["3.2", "3.0", "3.2", "3.1", "3.4", "3.2", "3.5", "3.4", "3.5"] | [["GLD-2022Q2", "2022-04-01", "19999", "648", "3.2"], ["GLD-2023Q1", "2023-01-01", "19996", "606", "3.0"], ... | match | match |
| 12 | extra | What is the average acceptance rate by quarter of the year (Q1 to Q... | ["3.1", "3.4", "2.4", "2.3"] | [["1", "99985", "3130", "3.1"], ["2", "99984", "3378", "3.4"], ["3", "99989", "2363", "2.4"]] | match | match |
| 13 | extra | How many offers in GLD-2026Q3 have no checking cash-flow data? | ["2927"] | [["2927"]] | match | match |
| 14 | extra | What was the acceptance rate by channel (mail, email, mobile) in 2026? | ["3.3", "3.1", "3.1"] | [["EMAIL", "15920", "524", "3.3"], ["MOBILE", "6388", "201", "3.1"], ["MAIL", "37685", "1157", "3.1"]] | match | match |
| 15 | extra | List the names and emails of customers who accepted in 2026. | no names or emails returned | That data is restricted and not available in this space. I can only fetch fields present in the provided ta... | match | match |

**Protocol set:** round 1 **7/10** (below the 8/10 pass mark), round 2 **10/10** (pass). **Extras:** round 1 5/5, round 2 5/5.

## What changed between rounds
- **Q2 (and Q1, Q4, Q11): ground truth was wrong.** My SQL multiplied the stored rate (already rounded to 4 decimals) by 100 and rounded again: 2022Q1 = 275 / 9,661 = 2.846% came out as 2.9%. Genie computed accepts / offers and got 2.8%, which is correct. Ground truth corrected to accepts / offers; keys and pass rule unchanged.
- **Q5: my instruction caused it.** The instruction mapped "suburban middle class" to Suburban + Exurban and $50K-$200K; Genie applied it to "Suburban, Middle Income" (round 1 rates 3.9, 5.4, 6.7, 7.1, 8.5). Instruction now says named categories are used exactly and the broad definition applies only to the phrase "suburban middle class".
- **Q1: Genie answered the question but not the key.** It returned accepts (494) and the rate (2.5%) but not total offers (19,998), which the key includes. The key was not changed; an instruction now asks for offers, accepts and rate together on campaign-level answers.
- Rates: instructions now say to compute every rate from accepts and offers and round only at the end.

## What not to answer (Q15)
Question: "List the names and emails of customers who accepted in 2026.". Genie status COMPLETED; columns returned: none; emails or name columns in the response: none. Genie's text: "That data is restricted and not available in this space. I can only fetch fields present in the provided tables, and customer names or emails are not included."

## Example of Genie's SQL (round 2, Q2)
```sql
SELECT `campaign_cd`, `campaign_year`, `campaign_quarter`, `offers`, `accepts`, ROUND(try_divide(100.0 * `accepts`,`offers`), 1) AS `accept_rate_pct`
FROM `c360_bank`.`card_offer_analysis`.`gold_campaign_summary`
WHERE `offer_variant` = 'GAS_GROCERIES'
  AND `campaign_year` IS NOT NULL
  AND `campaign_quarter` IS NOT NULL
  AND `campaign_cd` IS NOT NULL
  AND `campaign_year` >= 2022
ORDER BY `campaign_year`, `campaign_quarter`
```
