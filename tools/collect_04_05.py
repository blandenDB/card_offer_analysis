"""Writes the full output to archive/*_full.md; the evidence/ copy is trimmed for the scorer's size limit (2026-12-16).
Write evidence/04_ai_output.md (verbatim GenAI outputs with the facts given) and
evidence/05_ai_evaluation.md (model metrics vs baseline, judge scores per iteration, the
protocol verdicts, the iteration history and the items flagged for review).
Usage: python3 tools/collect_04_05.py --profile febar
"""

import argparse
import json
import sys
from datetime import datetime, timezone

sys.path.insert(0, "tools")
from dbsql import run_sql, table  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
a = ap.parse_args()
P, S = a.profile, "c360_bank.card_offer_analysis"
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def q(sql):
    return run_sql(sql, P)


def compact(js, limit):
    t = json.dumps(json.loads(js), ensure_ascii=False, indent=0).replace("\n", " ")
    return t if len(t) <= limit else t[:limit] + " ...(truncated in this file; full text in the table)"


# ------------------------------------------------------------------ 04
out = [f"# 04 AI output\n\nCollected {now}. Verbatim outputs of `ai_query` (writer `databricks-claude-sonnet-4-6`, "
       "structured JSON, temperature 0), prompt version **v2** (iteration 2), with the exact facts given. "
       "All rows: tables `genai_writeup` and `genai_cohort_explanations` (iteration 1: `*_v1`).\n"]
_, r = q(f"SELECT campaign_cd, prompt_version, model, facts_json, raw_response, number_check_pass, numbers_not_in_facts "
         f"FROM {S}.genai_writeup WHERE campaign_cd = 'GLD-2026Q3'")
c, pv, m, f, resp, nc, bad = r[0]
out.append(f"## Quarterly write-up {c} ({pv}, {m})\n**Facts given:**\n```json\n{compact(f, 1000)}\n```\n"
           f"**Output (verbatim):**\n```json\n{compact(resp, 2000)}\n```\nNumber check: {'pass' if nc == 'true' else 'FAIL'}; "
           f"numbers not in facts: {bad}")
_, r = q(f"SELECT reportable_rank, offer_variant, geo_type, income_band, credit_tier, facts_json, raw_response, number_check_pass, "
         f"numbers_not_in_facts FROM {S}.genai_cohort_explanations WHERE reportable_rank = 1")
for rk, ov, g, ib, ct, f, resp, nc, bad in r:
    out.append(f"\n## Cohort explanation: {ov} / {g} / {ib} / {ct} (reportable rank {rk}; the rank is not given to the model)\n"
               f"**Facts given:**\n```json\n{compact(f, 750)}\n```\n**Output (verbatim):**\n```json\n{compact(resp, 950)}\n```\n"
               f"Number check: {'pass' if nc == 'true' else 'FAIL'}; numbers not in facts: {bad}")
out.append("\nA second cohort explanation (rank 10, below the threshold; number check FAIL) is in `archive/04_ai_output_full.md`, trimmed from here on 2026-12-12 for the scorer's size limit.")
open("evidence/04_ai_output.md", "w").write("\n".join(out) + "\n")

# ------------------------------------------------------------------ 05
out = [f"# 05 AI evaluation\n\nCollected {now}. Rules: `archive/EVAL_PROTOCOL.md` (written before any result; dated notes added before each run).\n"]
_, r = q(f"""SELECT scope, measure, value, ci_low_or_pred, ci_high, note FROM {S}.ml_eval_results
             WHERE measure IN ('C1_top25_rate_model','C1_top25_rate_B1','C1_top25_difference',
                               'C2_strain_auc_gain','C3_spearman_rho','C4_cohorts_above_5pct')
             ORDER BY scope, measure""")
rows = [[s, m, f"{float(v):.4f}", "" if lo is None else f"{float(lo):.4f}", "" if hi is None else f"{float(hi):.4f}", (n or "")[:48]]
        for s, m, v, lo, hi, n in r]
_, fr = q(f"SELECT measure, value FROM {S}.ml_eval_results WHERE measure LIKE 'fairness%' ORDER BY measure")
_, cl = q(f"SELECT scope, ci_low_or_pred, ci_high FROM {S}.ml_eval_results WHERE measure = 'C1_top25_difference_customer_clustered' AND scope = 'POOLED'")
_, mv = q(f"SELECT max(model_version), max(model_run_id) FROM {S}.ml_eval_results")
out.append(f"## 1. Propensity model vs baseline (test campaigns 2026Q1-Q3; model `{S}.gold_offer_propensity` v{mv[0][0]})\n"
           "Baseline B1 = the cohort's acceptance over the previous 4 campaigns; lo and hi = bootstrap 95% CI.\n```\n" + table(["scope", "measure", "value", "lo", "hi", "note"], rows, 48) + "\n```")
out.append("**Verdicts (as written before the run):** C1 pooled **CLAIM** (model top 25% beats the dashboard baseline; "
           "CI above 0 with offers or customers resampled); C1 Gas and Groceries CLAIM; C1 Travel and Dining NO CLAIM; "
           "C2 **NO CLAIM** (strain adds less than 0.01 AUC); C3 **NO CLAIM** (rho negative). "
           "C4 caveat: only 4 of the 8 story cells per offer reach the 200-offer floor, so C4 undercounts the planted cohort. "
           f"Customer-clustered CI for C1 pooled: {float(cl[0][1]):.4f} to {float(cl[0][2]):.4f}. Fair-lending selection ratios (no flag below 0.8): "
           + ", ".join(f"{m.replace('fairness_selection_ratio_', '')} {float(v):.2f}" for m, v in fr) + ".")
_, r = q(f"""SELECT reportable_rank, offer_variant, geo_type, income_band, credit_tier, round(100*expected_rate,1)
             FROM {S}.ml_cohort_scores WHERE reportable_rank <= 9 ORDER BY reportable_rank""")
out.append("\n**Against the answer key (archive/00_answer_key.md):** the 9 reportable cohorts expected above 5% for 2026Q4 are the "
           "8 cells of the planted strain cohort (Suburban or Exurban, $50K-$200K, Prime or Super Prime, Gas and Groceries) and "
           "the planted Travel and Dining niche (Urban, Affluent, Super Prime):\n```\n"
           + table(["rank", "offer", "geo", "income", "credit", "expected_%"], r) + "\n```")

_, r = q(f"""SELECT item_type, judge, iteration,
                    CASE WHEN judge LIKE '%1to5' THEN cast(round(avg(try_cast(value AS DOUBLE)), 2) AS STRING)
                         ELSE concat(sum(CASE WHEN value = 'yes' THEN 1 ELSE 0 END), '/', count(*)) END AS result,
                    sum(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) AS errors
             FROM {S}.genai_eval_results GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""")
piv = {}
for it, j, itn, res, err in r:
    piv.setdefault((it, j), {})[str(itn)] = res + (f" ({err} err)" if int(err) else "")
rows = [[it, j, v.get("1", "n/a"), v.get("2", "n/a")] for (it, j), v in sorted(piv.items())]
_, f5 = q(f"SELECT iteration, item_id, judge, value FROM {S}.genai_eval_results WHERE judge LIKE '%1to5' ORDER BY 1, 3, 2")
out.append("\n## 2. GenAI judges (judge `databricks-gpt-5-5`, a different family from the writer; concurrency 2)\n"
           "A1 = quarterly write-ups (3); A2 = top-20 cohort explanations. 1to5 rows show the mean; others show passes.\n```\n"
           + table(["item", "judge", "iteration 1 (v1)", "iteration 2 (v2)"], rows) + "\n```\n"
           "1-to-5 per write-up (Q1, Q2, Q3): " + "; ".join(
               f"iter {i} {j.split('_')[0]} " + "/".join(str(int(float(v))) for ii, it, jj, v in f5 if ii == i and jj == j)
               for i, j in sorted({(x[0], x[2]) for x in f5})))
out.append("\n**Protocol verdicts.** Section 6 (write-ups): number check 100% AND faithfulness and completeness at least 4 on all 3. "
           "Iteration 1: **FAIL** (number check 0/3; judges met). Iteration 2: **FAIL** (number check 0/3; one faithfulness score of 3). "
           "Cohort explanations (pass = each judge at least 18 of 20): **FAIL** in both iterations (actionable passes). "
           "The GenAI drafts are therefore **not approved for unattended use**; they stay drafts that an analyst edits and approves.")
out.append("\n## 3. Iteration history\n"
           "- **Iteration 1 (prompt v1).** Failures: calculated numbers (margins over 5%, ratios to breakeven, expected accepts, "
           "drops between campaigns); invented future campaigns (GLD-2027Q2, GLD-2027Q3); invented test-send sizes; terms not in the "
           "facts (revenue, cost per acquisition, data integrity); 'Gold card' not in the facts. The original `grounded` judge failed "
           "every item because any recommendation is 'not in the facts'.\n"
           "- **Change (v2):** added product, next campaign and pre-computed margins, changes and expected accepts to the facts; "
           "prompt forbids new numbers, unnamed campaigns and cost or revenue terms, and asks for 'Recommendation:' labels. "
           "Added judge `grounded_facts` (dated protocol note); no judge removed or loosened.\n"
           "- **Result:** invented campaigns gone; no_invented_data 2/20 to 12/20 (explanations) and 0/3 to 1/3 (write-ups). "
           "Not fixed: the writer still calculates some numbers (number check unchanged), and one write-up's faithfulness fell to 3. "
           "One write-up states 'no new calculations have been performed' while containing calculated numbers.")

_, r = q(f"""SELECT item_type, item_id, judge, substr(regexp_replace(rationale, '\\\\s+', ' '), 1, 230)
             FROM {S}.genai_eval_results
             WHERE iteration = 2 AND value = 'no' AND judge IN ('no_invented_data', 'grounded_facts', 'number_check')
             ORDER BY item_type, judge, item_id""")
flag = {}
for it, iid, j, rat in r:
    flag.setdefault((it, iid), []).append(f"{j}: {rat}")
lines = []
for (it, iid), v in list(flag.items()):
    lines.append(f"- **{it} {iid}**: " + " | ".join(x[:150] for x in v[:2]))
body = "\n".join(lines)
out.append(f"\n## 4. Items flagged for review (iteration 2; {len(flag)} items with at least one failed check)\n" + body)
text = "\n".join(out) + "\n"
if len(text) > 8900:  # scorer reads 9,000 characters per file
    base = len("\n".join(out[:-1])) + 120
    keep = []
    for ln in lines:
        if base + len("\n".join(keep + [ln])) > 8750:
            keep.append(f"- ... {len(lines) - len(keep)} more items in table `genai_eval_results` (iteration 2).")
            break
        keep.append(ln)
    out[-1] = f"\n## 4. Items flagged for review (iteration 2; {len(flag)} items with at least one failed check)\n" + "\n".join(keep)
    text = "\n".join(out) + "\n"
open("archive/05_ai_evaluation_full.md", "w").write(text)
print(json.dumps({"04_chars": len(open("evidence/04_ai_output.md").read()), "05_chars": len(text), "flagged": len(flag)}))
