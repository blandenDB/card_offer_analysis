"""GenAI drafts with ai_query, on a small number of items only (never every row):
  A1  quarterly write-up for each test campaign (2026Q1-2026Q3), from aggregate facts;
  A2  explanation and next action for the top 20 reportable cohorts for the next campaign.
The rank is never given to the model (ranking stays in the score). Every row stores the
facts given, model, prompt version, the raw response, any error message, and a
deterministic number check (every number in the draft must appear in its facts).
Writes genai_writeup and genai_cohort_explanations. Prints a JSON summary."""

import argparse
import json
import re

import pandas as pd
from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--endpoint", required=True)
ap.add_argument("--prompt_version", default="v1")
ap.add_argument("--skip_if_current", default="false", help="skip when drafts already exist for this prompt version and the same top-20 cohorts")
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
INCOME = {"LT50K": "Lower Income", "50K_100K": "Middle Income", "100K_200K": "Upper Middle Income", "200K_PLUS": "Affluent"}
TIER = {"SP": "Super Prime", "PR": "Prime", "NP": "Near Prime", "SUB": "Subprime"}
OFFER = {"GAS_GROCERIES": "Gas and Groceries (3% cashback)", "TRAVEL_DINING": "Travel and Dining (5x points)"}


def pct(x):
    return None if x is None or pd.isna(x) else round(100 * float(x), 1)


RULES = """Rules:
- Use ONLY the facts in the JSON below. Do not invent people, names, amounts, dates, documents, systems, vendors or causes.
- Every number you write must appear in the facts exactly as given (percentages are already in percent, one decimal place).
- Compare rates with the 5.0% acceptance threshold and the 3.0% breakeven given in the facts.
- If you suggest why something happened, write it as a likely explanation (use "likely" or "may") and name the fact it rests on. Never state a cause as fact.
- Do not repeat a ranking as an insight; say what the numbers mean for the next campaign.
- Do not calculate any new number (no differences, ratios, products or estimates). If a number you want is not in the facts, say it in words instead.
- Name only campaigns that appear in the facts.
- Do not mention revenue, profit, cost, budgets, systems, data processes or test sizes: the facts do not contain them.
- Start every recommendation with "Recommendation:" and base it on a stated fact.
- Plain, short sentences for a bank executive."""

PROMPT_A1 = ("You draft the quarterly Gold card campaign write-up for the Chief Data Officer and the EVP - Data Analytics "
             "of a regional bank.\n" + RULES + "\nFacts:\n")
PROMPT_A2 = ("You explain one candidate target profile (a customer cohort and a Gold card offer) for the next campaign to a "
             "bank analyst who will approve, hold or reject it. Say whether the expected rate clears the 5.0% threshold, "
             "what in the facts supports it, and one concrete next action.\n" + RULES + "\nFacts:\n")

SCHEMA_A1 = {"type": "json_schema", "json_schema": {"name": "campaign_writeup", "strict": True, "schema": {
    "type": "object", "additionalProperties": False,
    "required": ["headline", "summary", "key_findings", "cohorts_to_watch", "next_actions", "caveats"],
    "properties": {
        "headline": {"type": "string"}, "summary": {"type": "string"},
        "key_findings": {"type": "array", "items": {"type": "string"}},
        "cohorts_to_watch": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                        "required": ["cohort", "offer", "rate_pct", "note"],
                                                        "properties": {"cohort": {"type": "string"}, "offer": {"type": "string"},
                                                                       "rate_pct": {"type": "number"}, "note": {"type": "string"}}}},
        "next_actions": {"type": "array", "items": {"type": "string"}},
        "caveats": {"type": "array", "items": {"type": "string"}}}}}}
DDL_A1 = ("headline STRING, summary STRING, key_findings ARRAY<STRING>, "
          "cohorts_to_watch ARRAY<STRUCT<cohort: STRING, offer: STRING, rate_pct: DOUBLE, note: STRING>>, "
          "next_actions ARRAY<STRING>, caveats ARRAY<STRING>")
SCHEMA_A2 = {"type": "json_schema", "json_schema": {"name": "cohort_explanation", "strict": True, "schema": {
    "type": "object", "additionalProperties": False,
    "required": ["why", "evidence", "next_action", "explanation_type", "caveat"],
    "properties": {"why": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}},
                   "next_action": {"type": "string"},
                   "explanation_type": {"type": "string", "enum": ["fact-based", "likely explanation"]},
                   "caveat": {"type": "string"}}}}}
DDL_A2 = "why STRING, evidence ARRAY<STRING>, next_action STRING, explanation_type STRING, caveat STRING"

NUM = re.compile(r"(?<![A-Za-z0-9_.])-?\d[\d,]*(?:\.\d+)?")


def _strings(obj, keys=False):
    """Every string and number in a JSON value (and the keys, for facts), never escaped."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if keys:
                yield str(k).replace("_", " ")
            yield from _strings(v, keys)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v, keys)
    elif obj is not None:
        yield str(obj)


def numbers_in(obj, keys=False):
    out = []
    for s in _strings(obj, keys):
        for m in NUM.findall(s):
            try:
                out.append(float(m.replace(",", "")))
            except ValueError:
                pass
    return out


def number_check(facts_json, response_json):
    """Every number in the draft must appear in the facts (values or field names), after rounding to 1 decimal."""
    if not response_json:
        return False, 0, ["no response"]
    allowed = numbers_in(json.loads(facts_json), keys=True)
    found = numbers_in(json.loads(response_json))
    bad = sorted({n for n in found if not any(abs(n - f) < 0.051 for f in allowed)})
    return len(bad) == 0, len(found), [str(int(b)) if b == int(b) else str(b) for b in bad]


def history_rows(hist):
    out, prev = [], None
    for _, h in hist.iterrows():
        rate = pct(h["accept_rate"])
        out.append({"campaign": h["campaign_cd"], "offers": int(h["offers"]), "accepts": int(h["accepts"]),
                    "accept_rate_pct": rate, "change_vs_previous_pts": None if prev is None else round(rate - prev, 1)})
        prev = rate
    return out


def as_dict(p):
    if p is None:
        return {}
    return p if isinstance(p, dict) else p.asDict(recursive=True)


def run_ai(rows, prompt, fmt, ddl, view):
    pdf = pd.DataFrame(rows)
    spark.createDataFrame(pdf).createOrReplaceTempView(view)
    q = f"""SELECT *, resp.result AS raw_response, resp.errorMessage AS error_message,
                   from_json(resp.result, '{ddl}') AS parsed
            FROM (SELECT *, ai_query('{a.endpoint}', concat(:prompt, facts_json),
                                     responseFormat => :fmt,
                                     modelParameters => named_struct('temperature', 0.0),
                                     failOnError => false) AS resp
                  FROM {view})"""
    return spark.sql(q, args={"prompt": prompt, "fmt": json.dumps(fmt)}).drop("resp").toPandas()


# ---------------- A1: facts per test campaign
cs = spark.table(f"{S}.gold_campaign_summary").toPandas()
co = spark.table(f"{S}.gold_cohort_acceptance").toPandas()
vb = spark.table(f"{S}.gold_vendor_vs_bank").toPandas()
pc = spark.table(f"{S}.gold_price_context").toPandas()
a1 = []
for cq in ["2026Q1", "2026Q2", "2026Q3"]:
    y, q = int(cq[:4]), int(cq[-1])
    ly = f"{y - 1}Q{q}"
    allr = cs[(cs["campaign_qtr"] == cq) & (cs["offer_variant"] == "ALL")].iloc[0]
    lyr = cs[(cs["campaign_qtr"] == ly) & (cs["offer_variant"] == "ALL")].iloc[0]
    by = cs[(cs["campaign_qtr"] == cq) & (cs["offer_variant"] != "ALL")]
    cells = co[(co["campaign_qtr"] == cq) & (co["offers"] >= 100)]
    above = cells[cells["accept_rate"] >= 0.05].sort_values("accept_rate", ascending=False)
    v = vb[(vb["campaign_cd"] == f"GLD-{cq}")]
    vt = v[v["dimension"] == "Total"].iloc[0]
    gap = v[v["comparable"]].assign(ab=lambda d: d["rate_gap_pts"].abs()).sort_values("ab", ascending=False).iloc[0]
    price = pc[pc["campaign_qtr"] == cq].iloc[0]
    facts = {
        "product": "Gold credit card offers (two variants)", "campaign": f"GLD-{cq}",
        "next_campaign": f"GLD-{y + (q == 4)}Q{q % 4 + 1}", "acceptance_threshold_pct": 5.0, "breakeven_pct": 3.0,
        "offers": int(allr["offers"]), "accepts": int(allr["accepts"]), "accept_rate_pct": pct(allr["accept_rate"]),
        "margin_vs_threshold_pts": round(pct(allr["accept_rate"]) - 5.0, 1),
        "margin_vs_breakeven_pts": round(pct(allr["accept_rate"]) - 3.0, 1),
        "same_quarter_last_year": {"campaign": f"GLD-{ly}", "accept_rate_pct": pct(lyr["accept_rate"]),
                                   "change_pts": round(pct(allr["accept_rate"]) - pct(lyr["accept_rate"]), 1)},
        "by_offer": [{"offer": OFFER[r["offer_variant"]], "offers": int(r["offers"]), "accepts": int(r["accepts"]),
                      "accept_rate_pct": pct(r["accept_rate"]),
                      "same_quarter_last_year_rate_pct": pct(cs[(cs["campaign_qtr"] == ly) & (cs["offer_variant"] == r["offer_variant"])].iloc[0]["accept_rate"]),
                      "change_vs_last_year_pts": round(pct(r["accept_rate"]) - pct(cs[(cs["campaign_qtr"] == ly) & (cs["offer_variant"] == r["offer_variant"])].iloc[0]["accept_rate"]), 1),
                      "margin_vs_threshold_pts": round(pct(r["accept_rate"]) - 5.0, 1)} for _, r in by.iterrows()],
        "cohorts_with_100_plus_offers": int(len(cells)), "cohorts_above_threshold": int(len(above)),
        "top_cohorts_above_threshold": [{"cohort": r["cohort_label"], "offer": OFFER[r["offer_variant"]], "offers": int(r["offers"]),
                                         "accepts": int(r["accepts"]), "accept_rate_pct": pct(r["accept_rate"]),
                                         "margin_vs_threshold_pts": round(pct(r["accept_rate"]) - 5.0, 1)}
                                        for _, r in above.head(5).iterrows()],
        "vendor_report": {"vendor_rate_pct": float(vt["vendor_rate_pct"]), "bank_rate_pct": float(vt["bank_rate_pct"]),
                          "largest_gap": {"dimension": gap["dimension"], "segment": gap["segment"],
                                          "vendor_rate_pct": float(gap["vendor_rate_pct"]), "bank_rate_pct": float(gap["bank_rate_pct"]),
                                          "gap_pts": float(gap["rate_gap_pts"])}},
        "grocery_prices_yoy_pct": pct(price["grocery_index_yoy_pct"]),
        "grocery_prices_note": "public BLS food-at-home index, South region, for the 3 months ending 2 months before the campaign",
    }
    a1.append({"campaign_cd": f"GLD-{cq}", "facts_json": json.dumps(facts)})
w = run_ai(a1, PROMPT_A1, SCHEMA_A1, DDL_A1, "v_a1_facts")
w = w.join(pd.json_normalize(w["parsed"].apply(as_dict)))
chk = w.apply(lambda r: number_check(r["facts_json"], r["raw_response"]), axis=1)
w["number_check_pass"], w["numbers_checked"], w["numbers_not_in_facts"] = zip(*chk)
w["model"], w["prompt_version"], w["prompt_text"] = a.endpoint, f"a1-{a.prompt_version}", PROMPT_A1
w["generated_at"] = pd.Timestamp.now(tz="UTC")
spark.createDataFrame(w.drop(columns=["parsed"])).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.genai_writeup")

# ---------------- A2: top 20 reportable cohorts for the next campaign
cs2 = spark.table(f"{S}.ml_cohort_scores").where("reportable_rank <= 20").toPandas()
a2 = []
for _, r in cs2.iterrows():
    hist = co[(co["offer_variant"] == r["offer_variant"]) & (co["geo_type"] == r["geo_type"]) & (co["income_band"] == r["income_band"])
              & (co["credit_tier"] == r["credit_tier"])].sort_values("campaign_qtr").tail(4)
    drivers = []
    for d in r["top_drivers"]:
        m = re.match(r"(.+) \(([+-]?\d+) pts\)", d)
        name, pts = (m.group(1), int(m.group(2))) if m else (d, None)
        name = (name.replace("geo_type=", "geography: ").replace("income_band=", "income band: ").replace("credit_tier=", "credit tier: ")
                .replace("campaign_quarter=", "campaign quarter: ").replace("_", " "))
        drivers.append({"driver": name, "points": pts})
    facts = {
        "product": "Gold credit card offer", "next_campaign": r["campaign_cd"], "acceptance_threshold_pct": 5.0, "breakeven_pct": 3.0,
        "cohort": f"{r['geo_type']} / {INCOME[r['income_band']]} / {TIER[r['credit_tier']]}", "offer": OFFER[r["offer_variant"]],
        "eligible_customers": int(r["eligible_customers"]), "expected_accept_rate_pct": pct(r["expected_rate"]),
        "expected_above_threshold": bool(r["above_threshold"]),
        "margin_vs_threshold_pts": round(pct(r["expected_rate"]) - 5.0, 1),
        "margin_vs_breakeven_pts": round(pct(r["expected_rate"]) - 3.0, 1),
        "expected_accepts_if_all_offered": int(round(r["eligible_customers"] * r["expected_rate"])),
        "history_last_4_campaigns": history_rows(hist),
        "model_drivers": drivers,
        "drivers_note": "points = the model's lift over an average customer (100 points = 1.0 on the log-odds scale)",
    }
    a2.append({"campaign_cd": r["campaign_cd"], "offer_variant": r["offer_variant"], "geo_type": r["geo_type"],
               "income_band": r["income_band"], "credit_tier": r["credit_tier"], "reportable_rank": int(r["reportable_rank"]),
               "facts_json": json.dumps(facts)})
e = run_ai(a2, PROMPT_A2, SCHEMA_A2, DDL_A2, "v_a2_facts")
e = e.join(pd.json_normalize(e["parsed"].apply(as_dict)))
chk = e.apply(lambda r: number_check(r["facts_json"], r["raw_response"]), axis=1)
e["number_check_pass"], e["numbers_checked"], e["numbers_not_in_facts"] = zip(*chk)
e["model"], e["prompt_version"], e["prompt_text"] = a.endpoint, f"a2-{a.prompt_version}", PROMPT_A2
e["generated_at"] = pd.Timestamp.now(tz="UTC")
spark.createDataFrame(e.drop(columns=["parsed"])).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.genai_cohort_explanations")

print(json.dumps({"endpoint": a.endpoint, "prompt_version": a.prompt_version,
                  "writeups": int(len(w)), "writeup_errors": int(w["error_message"].notna().sum()),
                  "writeup_number_check_pass": int(w["number_check_pass"].sum()),
                  "cohort_explanations": int(len(e)), "explanation_errors": int(e["error_message"].notna().sum()),
                  "explanation_number_check_pass": int(e["number_check_pass"].sum())}))
