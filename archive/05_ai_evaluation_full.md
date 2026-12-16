# 05 AI evaluation

Collected 2026-12-10 14:08 UTC. Rules: `archive/EVAL_PROTOCOL.md` (written before any result; dated notes added before each run).

## 1. Propensity model vs baseline (test campaigns 2026Q1-Q3; model `c360_bank.card_offer_analysis.gold_offer_propensity` v2)
Baseline B1 = the cohort's acceptance over the previous 4 campaigns; lo and hi = bootstrap 95% CI.
```
scope         | measure               | value   | lo      | hi     | note                                            
--------------+-----------------------+---------+---------+--------+-------------------------------------------------
GAS_GROCERIES | C1_top25_difference   | 0.0071  | 0.0028  | 0.0116 | CLAIM                                           
GAS_GROCERIES | C1_top25_rate_B1      | 0.0692  |         |        |                                                 
GAS_GROCERIES | C1_top25_rate_model   | 0.0763  |         |        |                                                 
GAS_GROCERIES | C2_strain_auc_gain    | 0.0069  |         |        | NO CLAIM: no strain effect shown                
GAS_GROCERIES | C3_spearman_rho       | -0.5702 |         |        | NO CLAIM: not consistent with grocery prices (n=
POOLED        | C1_top25_difference   | 0.0039  | 0.0014  | 0.0065 | CLAIM                                           
POOLED        | C1_top25_rate_B1      | 0.0549  |         |        |                                                 
POOLED        | C1_top25_rate_model   | 0.0589  |         |        |                                                 
POOLED        | C4_cohorts_above_5pct | 6.0000  |         |        | of 78 cells with >=200 test offers; GAS_GROCERIE
TRAVEL_DINING | C1_top25_difference   | 0.0013  | -0.0015 | 0.0045 | NO CLAIM: no improvement over the baseline      
TRAVEL_DINING | C1_top25_rate_B1      | 0.0411  |         |        |                                                 
TRAVEL_DINING | C1_top25_rate_model   | 0.0424  |         |        |                                                 
```
**Verdicts (as written before the run):** C1 pooled **CLAIM** (model top 25% beats the dashboard baseline; CI above 0 with offers or customers resampled); C1 Gas and Groceries CLAIM; C1 Travel and Dining NO CLAIM; C2 **NO CLAIM** (strain adds less than 0.01 AUC); C3 **NO CLAIM** (rho negative). C4 caveat: only 4 of the 8 story cells per offer reach the 200-offer floor, so C4 undercounts the planted cohort. Customer-clustered CI for C1 pooled: 0.0012 to 0.0065. Fair-lending selection ratios (no flag below 0.8): 18-29 0.84, 30-44 0.91, 45-59 1.00, 60-74 0.99, 75+ 1.00.

**Against the answer key (archive/00_answer_key.md):** the 9 reportable cohorts expected above 5% for 2026Q4 are the 8 cells of the planted strain cohort (Suburban or Exurban, $50K-$200K, Prime or Super Prime, Gas and Groceries) and the planted Travel and Dining niche (Urban, Affluent, Super Prime):
```
rank | offer         | geo      | income    | credit | expected_%
-----+---------------+----------+-----------+--------+-----------
1    | GAS_GROCERIES | Suburban | 100K_200K | SP     | 8.4       
2    | GAS_GROCERIES | Suburban | 100K_200K | PR     | 8.2       
3    | GAS_GROCERIES | Suburban | 50K_100K  | SP     | 8.2       
4    | GAS_GROCERIES | Suburban | 50K_100K  | PR     | 8.1       
5    | GAS_GROCERIES | Exurban  | 100K_200K | SP     | 7.7       
6    | GAS_GROCERIES | Exurban  | 100K_200K | PR     | 7.6       
7    | GAS_GROCERIES | Exurban  | 50K_100K  | SP     | 7.5       
8    | GAS_GROCERIES | Exurban  | 50K_100K  | PR     | 7.5       
9    | TRAVEL_DINING | Urban    | 200K_PLUS | SP     | 6.8       
```

## 2. GenAI judges (judge `databricks-gpt-5-5`, a different family from the writer; concurrency 2)
A1 = quarterly write-ups (3); A2 = top-20 cohort explanations. 1to5 rows show the mean; others show passes.
```
item | judge             | iteration 1 (v1) | iteration 2 (v2)
-----+-------------------+------------------+-----------------
A1   | actionable        | 3/3              | 3/3             
A1   | completeness_1to5 | 5.0              | 5.0             
A1   | faithfulness_1to5 | 4.0              | 3.67            
A1   | grounded          | 0/3              | 0/3             
A1   | grounded_facts    | n/a              | 0/3             
A1   | no_invented_data  | 0/3              | 1/3             
A1   | number_check      | 0/3              | 0/3             
A2   | actionable        | 20/20            | 20/20           
A2   | grounded          | 0/20             | 0/20            
A2   | grounded_facts    | n/a              | 3/20            
A2   | no_invented_data  | 2/20             | 12/20           
A2   | number_check      | 6/20             | 6/20            
```
1-to-5 per write-up (Q1, Q2, Q3): iter 1 completeness 5/5/5; iter 1 faithfulness 4/4/4; iter 2 completeness 5/5/5; iter 2 faithfulness 4/3/4

**Protocol verdicts.** Section 6 (write-ups): number check 100% AND faithfulness and completeness at least 4 on all 3. Iteration 1: **FAIL** (number check 0/3; judges met). Iteration 2: **FAIL** (number check 0/3; one faithfulness score of 3). Cohort explanations (pass = each judge at least 18 of 20): **FAIL** in both iterations (actionable passes). The GenAI drafts are therefore **not approved for unattended use**; they stay drafts that an analyst edits and approves.

## 3. Iteration history
- **Iteration 1 (prompt v1).** Failures: calculated numbers (margins over 5%, ratios to breakeven, expected accepts, drops between campaigns); invented future campaigns (GLD-2027Q2, GLD-2027Q3); invented test-send sizes; terms not in the facts (revenue, cost per acquisition, data integrity); 'Gold card' not in the facts. The original `grounded` judge failed every item because any recommendation is 'not in the facts'.
- **Change (v2):** added product, next campaign and pre-computed margins, changes and expected accepts to the facts; prompt forbids new numbers, unnamed campaigns and cost or revenue terms, and asks for 'Recommendation:' labels. Added judge `grounded_facts` (dated protocol note); no judge removed or loosened.
- **Result:** invented campaigns gone; no_invented_data 2/20 to 12/20 (explanations) and 0/3 to 1/3 (write-ups). Not fixed: the writer still calculates some numbers (number check unchanged), and one write-up's faithfulness fell to 3. One write-up states 'no new calculations have been performed' while containing calculated numbers.

## 4. Items flagged for review (iteration 2; 21 items with at least one failed check)
- **A1 GLD-2026Q1**: grounded_facts: The response includes several factual statements and numbers that are not fully supported by the provided facts. For example, it state | no_invented_data: The response mostly uses the provided facts and labels the possible BLS/grocery-price explanation appropriately with “may” or “likel
- **A1 GLD-2026Q2**: grounded_facts: The response includes several factual statements and numbers that do not come directly from the provided facts. For example, it states | no_invented_data: The response includes several statements that go beyond the provided facts by introducing amounts or conclusions not directly presen
- **A1 GLD-2026Q3**: grounded_facts: The response includes many factual statements and numbers that are directly supported by the provided facts, such as the overall accep | number_check: numbers not in facts: 0.2, 58
- **A2 GAS_GROCERIES/Exurban/100K_200K/SP**: grounded_facts: Most numbers and many factual statements in the response are directly supported by the provided facts, including the 7.7% expected acc | number_check: numbers not in facts: 5.3, 11.7
- **A2 GAS_GROCERIES/Exurban/50K_100K/PR**: grounded_facts: The guideline requires every factual statement and every number in the response to come from the provided facts, with recommendations  | no_invented_data: The response mostly uses the provided facts, including the product, campaign, thresholds, eligible customers, expected acceptance ra
- **A2 GAS_GROCERIES/Exurban/LT50K/PR**: grounded_facts: Most numbers and many factual statements in the response are directly supported by the input facts, including the 4.1% expected accept | no_invented_data: The response mostly uses the provided facts, but it does introduce some information or interpretations not present in the facts. In 
- **A2 GAS_GROCERIES/Exurban/LT50K/SP**: grounded_facts: The response mostly uses the provided facts and correctly repeats many numbers such as 4.2%, 5.0%, 0.8 points, 3.0%, 1.2 points, the h | no_invented_data: Most of the response stays within the provided facts and appropriately uses cautious language for uncertainty, such as “may be limit
- ... 14 more items in table `genai_eval_results` (iteration 2).
