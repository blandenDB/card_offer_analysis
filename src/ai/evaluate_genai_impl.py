"""Evaluate the GenAI drafts with MLflow 3 GenAI evaluation (EVAL_PROTOCOL.md section 6 and
the 2026-12-09 / 2026-12-10 notes):
  - three Guidelines judges on every item (A1 write-ups and A2 cohort explanations);
  - section 6 judges for the A1 write-ups: faithfulness and completeness, 1 to 5;
  - the deterministic number check (computed in genai.py) is carried into the results.
Judge model: a different family from the writer. Concurrency is limited.
Writes genai_eval_results (one row per item and judge). Prints a JSON summary."""

import argparse
import json
import os
import re

os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "2")

import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole  # noqa: E402
from mlflow.entities import Feedback  # noqa: E402
from mlflow.genai.scorers import Guidelines, scorer  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--judge_endpoint", required=True)
ap.add_argument("--iteration", default="1")
ap.add_argument("--skip_if_done", default="false", help="skip when this iteration is already evaluated")
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
spark = SparkSession.builder.getOrCreate()
w = WorkspaceClient()
JUDGE = f"databricks:/{a.judge_endpoint}"

GUIDELINES = {
    "grounded": "The response uses only the facts in the inputs. Every number, campaign, cohort and claim in the response "
                "can be found in, or directly read from, the facts. Wording that restates a fact is fine.",
    "actionable": "The response includes at least one specific next step that an analyst or campaign owner can take for the "
                  "next campaign, tied to a named cohort, offer or campaign in the facts.",
    "grounded_facts": "Every factual statement and every number in the response comes from the facts in the inputs. "
                      "Recommendations and next steps are allowed if they are presented as recommendations and are based on "
                      "facts that are stated.",
    "no_invented_data": "The response does not invent people, names, amounts, dates, documents, vendors, systems or causes that "
                        "are not in the facts, and any explanation of why something happened is labelled as likely or possible, "
                        "not stated as a fact.",
}
scorers_all = [Guidelines(name=n, guidelines=g, model=JUDGE) for n, g in GUIDELINES.items()]


def judge_1to5(name, question, inputs, outputs):
    prompt = (f"You are grading a draft written for a bank executive.\n{question}\n"
              "Score from 1 (very poor) to 5 (excellent). Reply with JSON only: {\"score\": <1-5 integer>, \"rationale\": \"<one or two sentences>\"}.\n"
              f"FACTS GIVEN TO THE WRITER:\n{inputs['facts']}\n\nDRAFT:\n{outputs['response']}")
    try:
        r = w.serving_endpoints.query(name=a.judge_endpoint, messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)])
        txt = r.choices[0].message.content
        js = json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
        return Feedback(name=name, value=int(js["score"]), rationale=js.get("rationale", ""))
    except Exception as e:  # keep the error, never drop the item
        return Feedback(name=name, error=str(e)[:500])


@scorer
def faithfulness_1to5(inputs, outputs):
    return judge_1to5("faithfulness_1to5", "FAITHFULNESS: are all statements and numbers supported by the facts, with no "
                      "invented data and causes labelled as likely?", inputs, outputs)


@scorer
def completeness_1to5(inputs, outputs):
    return judge_1to5("completeness_1to5", "COMPLETENESS: does the draft cover the campaign result against the 5% threshold "
                      "and 3% breakeven, the change vs last year, the offers, the cohorts above threshold, the vendor comparison, "
                      "and give next actions?", inputs, outputs)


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


wu = spark.table(f"{S}.genai_writeup").toPandas()
ce = spark.table(f"{S}.genai_cohort_explanations").toPandas()
# recompute the deterministic number check with the current checker and store it with the drafts
for df_, name in [(wu, "genai_writeup"), (ce, "genai_cohort_explanations")]:
    chk = df_.apply(lambda r: number_check(r["facts_json"], r["raw_response"]), axis=1)
    df_["number_check_pass"], df_["numbers_checked"], df_["numbers_not_in_facts"] = zip(*chk)
    spark.createDataFrame(df_).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.{name}")
items = []
for _, r in wu.iterrows():
    items.append(("A1", r["campaign_cd"], r["facts_json"], r["raw_response"] or "", bool(r["number_check_pass"]),
                  list(r["numbers_not_in_facts"]), r["prompt_version"], r["model"]))
for _, r in ce.iterrows():
    key = f"{r['offer_variant']}/{r['geo_type']}/{r['income_band']}/{r['credit_tier']}"
    items.append(("A2", key, r["facts_json"], r["raw_response"] or "", bool(r["number_check_pass"]),
                  list(r["numbers_not_in_facts"]), r["prompt_version"], r["model"]))

mlflow.set_registry_uri("databricks-uc")
user = spark.sql("SELECT current_user()").collect()[0][0]
mlflow.set_experiment(f"/Users/{user}/card_offer_genai_eval")
rows = []
for kind, sc in [("A1", scorers_all + [faithfulness_1to5, completeness_1to5]), ("A2", scorers_all)]:
    sub = [it for it in items if it[0] == kind]
    data = [{"inputs": {"facts": it[2], "item": it[1]}, "outputs": {"response": it[3]}} for it in sub]
    with mlflow.start_run(run_name=f"genai_eval_{kind}_iter{a.iteration}"):
        res = mlflow.genai.evaluate(data=data, scorers=sc)
    tr = mlflow.search_traces(run_id=res.run_id)
    for _, t in tr.iterrows():
        req = t["request"] if isinstance(t["request"], dict) else json.loads(t["request"])
        req = req.get("inputs", req) if isinstance(req, dict) else {}
        item = req.get("item")
        meta = next(it for it in sub if it[1] == item)
        for asm in t["assessments"]:
            d = asm if isinstance(asm, dict) else (asm.to_dictionary() if hasattr(asm, "to_dictionary") else vars(asm))
            fb = d.get("feedback") or {}
            if not isinstance(fb, dict):
                fb = fb.to_dictionary() if hasattr(fb, "to_dictionary") else vars(fb)
            val = fb.get("value", d.get("value"))
            err = fb.get("error") or d.get("error")
            if isinstance(err, dict):
                err = err.get("error_message") or err.get("error_code") or json.dumps(err)[:300]
            rows.append({"iteration": int(a.iteration), "item_type": kind, "item_id": item,
                         "judge": d.get("assessment_name") or d.get("name"),
                         "value": None if val is None else str(val), "rationale": d.get("rationale"),
                         "error": None if err is None else str(err)[:500],
                         "judge_model": a.judge_endpoint, "writer_model": meta[7], "prompt_version": meta[6],
                         "eval_run_id": res.run_id})
    for it in sub:
        rows.append({"iteration": int(a.iteration), "item_type": kind, "item_id": it[1], "judge": "number_check",
                     "value": "yes" if it[4] else "no", "rationale": "numbers not in facts: " + (", ".join(it[5]) or "none"),
                     "error": None, "judge_model": "deterministic", "writer_model": it[7], "prompt_version": it[6],
                     "eval_run_id": res.run_id})

out = pd.DataFrame(rows)
mode = "overwrite" if a.iteration == "1" else "append"
spark.createDataFrame(out).write.mode(mode).option("mergeSchema", "true").saveAsTable(f"{S}.genai_eval_results")
summ = out.groupby(["item_type", "judge"]).apply(
    lambda g: {"items": int(len(g)), "pass_or_mean": (round(pd.to_numeric(g["value"], errors="coerce").mean(), 2)
                                                      if g["judge"].iloc[0].endswith("1to5") else int((g["value"] == "yes").sum())),
               "errors": int(g["error"].notna().sum())}).to_dict()
print(json.dumps({"iteration": a.iteration, "judge": a.judge_endpoint, "summary": {f"{k[0]}/{k[1]}": v for k, v in summ.items()}}))
