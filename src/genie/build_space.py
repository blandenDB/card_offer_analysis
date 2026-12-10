"""Create or update the Genie space "Gold Card Offers" from a serialized definition, then
export the live definition to src/genie/space.json (reproducible).

Tables: five governed gold tables only (row filter and masks apply to offer_detail).
Benchmarks come from src/genie/benchmarks.json (written before the space).
Usage: python3 src/genie/build_space.py --profile febar
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0, "tools")
from dbsql import warehouse_id  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
a = ap.parse_args()
S = "c360_bank.card_offer_analysis"
META = "src/genie/space_meta.json"


def gid(text):
    return hashlib.md5(text.encode()).hexdigest()  # stable 32-hex ids


def api(method, path, body=None):
    cmd = ["databricks", "api", method, path, "--profile", a.profile]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{method} {path} failed: {r.stderr[-1500:]}")
    t = r.stdout
    return json.loads(t[t.find("{"):]) if "{" in t else {}


INSTRUCTIONS = """PURPOSE: Answer questions from the Chief Data Officer and the EVP - Data Analytics of a regional bank about quarterly Gold credit card offer campaigns: acceptance by campaign, offer and customer cohort, the bank's results vs the vendor's report, and the cohorts expected to clear the threshold in the next campaign.

DATA: Campaigns are quarterly, GLD-2022Q1 to GLD-2026Q3 (19 campaigns, about 20,000 offers each). The latest completed campaign is GLD-2026Q3. The next campaign is GLD-2026Q4 (forecast only, in ml_cohort_scores). Two offers: GAS_GROCERIES = Gold 3% cashback on gas and groceries; TRAVEL_DINING = Gold 5x points on travel and dining.

DEFINITIONS:
- Acceptance rate = accepts / offers. Rates are stored as fractions (0.034); always show them as percent with one decimal (3.4%).
- For a group of campaigns or cohorts, compute sum(accepts) / sum(offers); never average the rates.
- 5% acceptance threshold: a cohort's rate in one campaign; at or above 5% means it clears the threshold.
- 3% breakeven: below 3% a campaign loses money.
- Board target: +8% new Gold cards by year 3 (total cards, not a rate).
- Cohort = geography type x income band x credit tier, for one offer. Income bands: LT50K = Lower Income (<$50K), 50K_100K = Middle Income, 100K_200K = Upper Middle Income, 200K_PLUS = Affluent. Credit tiers: SP = Super Prime (740+), PR = Prime (680-739), NP = Near Prime (620-679).
- Use named categories exactly: "Suburban" = geo_type 'Suburban' only; "Middle Income" = income_band '50K_100K' only. Only the phrase "suburban middle class" (or "middle class suburbs") means geo_type in (Suburban, Exurban) and income_band in (50K_100K, 100K_200K).
- Compute every rate from accepts and offers (sum(accepts) / sum(offers)) and round only the final percent; do not re-round the stored accept_rate.

HOW TO ANSWER:
- Overall campaign results: gold_campaign_summary with offer_variant = 'ALL'; per offer: offer_variant = 'GAS_GROCERIES' or 'TRAVEL_DINING'. For any campaign-level answer, show offers, accepts and the acceptance rate together.
- Cohort questions: gold_cohort_acceptance. When ranking cohorts by rate, only include cohorts with at least 100 offers in that campaign, and break ties by more offers.
- Region, city, branch, channel or cash-flow questions: offer_detail (one row per offer; accepted = 1 if accepted).
- Vendor vs bank: gold_vendor_vs_bank; the Household Income dimension is not comparable (different bands).
- Next campaign (GLD-2026Q4): ml_cohort_scores, only rows with reportable = true (200+ eligible customers, known geography); expected_rate is a model forecast, say so.

DO NOT ANSWER:
- Requests for customer names, emails, addresses, birth dates, exact ages, exact incomes or credit scores: they are not in this space; say the data is restricted.
- Do not recommend targeting or excluding customers by age; age_group is for fair-lending reporting only.
- Do not state why customers accepted as a fact; the data shows what happened, not why."""

EXAMPLES = [
    ("What was the overall acceptance rate in GLD-2026Q1?",
     f"SELECT offers, accepts, round(100 * accepts / offers, 1) AS accept_rate_pct FROM {S}.gold_campaign_summary WHERE campaign_cd = 'GLD-2026Q1' AND offer_variant = 'ALL'"),
    ("What was the Travel and Dining acceptance rate in each year?",
     f"SELECT campaign_year, round(100 * sum(accepts) / sum(offers), 1) AS accept_rate_pct FROM {S}.gold_campaign_summary WHERE offer_variant = 'TRAVEL_DINING' GROUP BY campaign_year ORDER BY campaign_year"),
    ("Top 3 cohorts by acceptance rate in GLD-2025Q2",
     f"SELECT cohort_label, offer_variant, offers, accepts, round(100 * accepts / offers, 1) AS accept_rate_pct FROM {S}.gold_cohort_acceptance WHERE campaign_qtr = '2025Q2' AND offers >= 100 ORDER BY accepts / offers DESC, offers DESC LIMIT 3"),
    ("What was the acceptance rate by banking region in 2025?",
     f"SELECT banking_region, round(100 * avg(accepted), 2) AS accept_rate_pct, count(*) AS offers FROM {S}.offer_detail WHERE campaign_year = 2025 GROUP BY banking_region ORDER BY avg(accepted) DESC"),
    ("Which cohorts are forecast above 3% but below 5% for the next campaign?",
     f"SELECT offer_variant, geo_type, income_band, credit_tier, eligible_customers, round(100 * expected_rate, 1) AS expected_rate_pct FROM {S}.ml_cohort_scores WHERE campaign_cd = 'GLD-2026Q4' AND reportable AND expected_rate >= 0.03 AND expected_rate < 0.05 ORDER BY expected_rate DESC"),
]
SAMPLES = [
    "What was the overall acceptance rate in the latest campaign?",
    "Which cohorts cleared the 5% threshold in GLD-2026Q2?",
    "How has the Gas and Groceries acceptance rate changed since 2022?",
    "Which cohorts are expected to clear 5% in the next campaign?",
    "Where does the vendor's report differ most from our own numbers?",
]
EXCLUDE = {f"{S}.ml_cohort_scores": ["rank", "model_version", "campaign_quarter"],
           f"{S}.offer_detail": ["age_at_drop"]}
DESCRIBE = {
    f"{S}.gold_campaign_summary": {"offer_variant": "GAS_GROCERIES, TRAVEL_DINING, or ALL (both offers together)",
                                   "accept_rate": "accepts / offers as a fraction; show as percent",
                                   "at_or_above_breakeven": "accept_rate >= 3%", "above_threshold": "accept_rate >= 5%"},
    f"{S}.gold_cohort_acceptance": {"accept_rate": "accepts / offers as a fraction; show as percent",
                                    "above_threshold": "accept_rate >= 5% (the acceptance threshold)",
                                    "cohort_label": "geography / income / credit tier, in words"},
    f"{S}.ml_cohort_scores": {"expected_rate": "model forecast of acceptance for the next campaign (fraction)",
                              "reportable": "true if 200+ eligible customers and known geography; only these are shown",
                              "reportable_rank": "rank among reportable cohorts by expected_rate",
                              "eligible_customers": "customers eligible for the next campaign in this cohort",
                              "top_drivers": "the 3 model components that lift this cohort most (points)"},
    f"{S}.gold_vendor_vs_bank": {"rate_gap_pts": "vendor rate minus bank rate, in percentage points",
                                 "comparable": "false for Household Income (bands differ)"},
}

bench = json.load(open("src/genie/benchmarks.json"))
tables = []
for t in sorted([f"{S}.gold_campaign_summary", f"{S}.gold_cohort_acceptance", f"{S}.gold_vendor_vs_bank",
                 f"{S}.ml_cohort_scores", f"{S}.offer_detail"]):
    cc = [{"column_name": c, "exclude": True} for c in EXCLUDE.get(t, [])]
    cc += [{"column_name": c, "description": [d]} for c, d in DESCRIBE.get(t, {}).items()]
    entry = {"identifier": t}
    if cc:
        entry["column_configs"] = sorted(cc, key=lambda x: x["column_name"])
    tables.append(entry)

space = {
    "version": 2,
    "config": {"sample_questions": sorted([{"id": gid("s" + q), "question": [q]} for q in SAMPLES], key=lambda x: x["id"])},
    "data_sources": {"tables": tables},
    "instructions": {
        "text_instructions": [{"id": gid("instructions"), "content": [INSTRUCTIONS]}],
        "example_question_sqls": sorted([{"id": gid("e" + q), "question": [q], "sql": [s]} for q, s in EXAMPLES], key=lambda x: x["id"]),
        "join_specs": sorted([
            {"id": gid("j1"), "left": {"identifier": f"{S}.offer_detail", "alias": "o"},
             "right": {"identifier": f"{S}.gold_cohort_acceptance", "alias": "c"},
             "sql": ["`o`.`campaign_cd` = `c`.`campaign_cd` AND `o`.`offer_variant` = `c`.`offer_variant` AND `o`.`geo_type` = `c`.`geo_type` "
                     "AND `o`.`income_band` = `c`.`income_band` AND `o`.`credit_tier` = `c`.`credit_tier`",
                     "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"]},
            {"id": gid("j2"), "left": {"identifier": f"{S}.gold_cohort_acceptance", "alias": "c"},
             "right": {"identifier": f"{S}.gold_campaign_summary", "alias": "s"},
             "sql": ["`c`.`campaign_cd` = `s`.`campaign_cd` AND `c`.`offer_variant` = `s`.`offer_variant`",
                     "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"]},
        ], key=lambda x: x["id"]),
    },
    "benchmarks": {"questions": sorted([{"id": gid("b" + str(q["id"])), "question": [q["question"]],
                                         "answer": [{"format": "SQL", "content": [q["sql"]]}]}
                                        for q in bench["questions"] if q["sql"]], key=lambda x: x["id"])},
}

body = {"title": "Gold Card Offers", "warehouse_id": warehouse_id(a.profile),
        "description": "Gold card campaign acceptance for the CDO and the EVP - Data Analytics (governed gold tables).",
        "serialized_space": json.dumps(space)}
meta = json.load(open(META)) if os.path.exists(META) else {}
if meta.get("space_id"):
    res = api("patch", f"/api/2.0/genie/spaces/{meta['space_id']}", body)
    sid = meta["space_id"]
else:
    res = api("post", "/api/2.0/genie/spaces", body)
    sid = res["space_id"]
    json.dump({"space_id": sid, "title": body["title"]}, open(META, "w"), indent=1)
live = api("get", f"/api/2.0/genie/spaces/{sid}?include_serialized_space=true")
exported = json.loads(live["serialized_space"])
json.dump(exported, open("src/genie/space.json", "w"), indent=1)
print(json.dumps({"space_id": sid, "tables": len(exported["data_sources"]["tables"]),
                  "benchmarks": len(exported.get("benchmarks", {}).get("questions", [])),
                  "examples": len(exported["instructions"].get("example_question_sqls", [])),
                  "joins": len(exported["instructions"].get("join_specs", []))}))
