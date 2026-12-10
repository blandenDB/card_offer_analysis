"""Train, evaluate (EVAL_PROTOCOL.md) and batch-score the Gold offer propensity model.

- One logistic regression per offer variant (GAS_GROCERIES, TRAVEL_DINING), scikit-learn.
- Features are point in time (built in gold_offer_features). Age is never a feature.
- Split by time: train 2022Q1-2025Q4, test 2026Q1-2026Q3; C tuned inside train
  (fit up to 2024Q4, validate on 2025), then refit on all train.
- Every scored row stores the score, each named component (logit contribution vs the
  average training customer, full precision, and as points = 100 x contribution) and the
  top 3 drivers.
- Logged with MLflow; registered in Unity Catalog as <catalog>.<schema>.gold_offer_propensity.
- Writes: ml_test_scores, ml_eval_results, ml_offer_scores (next campaign).
Prints a JSON run summary.
"""

import argparse
import json

import mlflow
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from pyspark.sql import SparkSession
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--seed", type=int, default=20261209)
ap.add_argument("--allow_rerun", default="false", help="EVAL_PROTOCOL section 8: one scored run; a rerun needs a dated note")
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
SEED = a.seed
spark = SparkSession.builder.getOrCreate()
if spark.catalog.tableExists(f"{S}.ml_eval_results") and a.allow_rerun.lower() != "true":
    print(json.dumps({"skipped": True, "reason": "scored run already exists (EVAL_PROTOCOL section 8); pass --allow_rerun true with a dated note"}))
    raise SystemExit(0)
rng = np.random.default_rng(SEED)

SEGMENT_CAT = ["geo_type", "income_band", "credit_tier", "campaign_quarter"]
STRAIN_NUM = ["checking_net_flow_ratio", "savings_change_3q", "nsf_count_last_q", "nsf_count_4q", "checking_balance"]
OTHER_NUM = ["tenure_years", "digital_active", "prior_offers", "grocery_index_yoy_pct"]
FULL_CAT, FULL_NUM = SEGMENT_CAT, STRAIN_NUM + OTHER_NUM
VARIANTS = ["GAS_GROCERIES", "TRAVEL_DINING"]
TRAIN_END, TEST_YEAR = "2025Q4", 2026
C_GRID = [0.01, 0.1, 1.0, 10.0]

df = spark.table(f"{S}.gold_offer_features").toPandas()
df["campaign_quarter"] = df["campaign_quarter"].astype(str)
df["digital_active"] = df["digital_active"].astype(float)
for c in FULL_NUM:
    df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
train = df[df["campaign_qtr"] <= TRAIN_END].copy()
test = df[df["campaign_year"] == TEST_YEAR].copy()
assert train["feature_asof_date"].max() < test["campaign_start"].min(), "timing rule: train features must predate test campaigns"


def make_pipe(cat, num, C):
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat),
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num),
    ])
    return Pipeline([("pre", pre), ("lr", LogisticRegression(C=C, max_iter=2000, solver="lbfgs"))])


def fit_tuned(d, cat, num):
    tr, va = d[d["campaign_qtr"] <= "2024Q4"], d[d["campaign_qtr"].between("2025Q1", "2025Q4")]
    best = max(C_GRID, key=lambda C: roc_auc_score(va["accepted"], make_pipe(cat, num, C).fit(tr[cat + num], tr["accepted"]).predict_proba(va[cat + num])[:, 1]))
    return make_pipe(cat, num, best).fit(d[cat + num], d["accepted"]), best


def components(pipe, X, cat, num):
    """Logit contribution of each named feature vs the average training row (sums to logit - base)."""
    pre, lr = pipe.named_steps["pre"], pipe.named_steps["lr"]
    Z = pre.transform(X)
    names = pre.get_feature_names_out()
    coef = lr.coef_[0]
    mean_z = pipe._train_mean_z
    contrib = (Z - mean_z) * coef
    groups = {}
    for j, n in enumerate(names):
        g = n.split("__", 1)[1]
        g = next((c for c in cat if g.startswith(c + "_")), g)
        groups.setdefault(g, []).append(j)
    comp = {g: contrib[:, idx].sum(axis=1) for g, idx in groups.items()}
    base = float(lr.intercept_[0] + (mean_z * coef).sum())
    return comp, base


def label_for(g, row):
    v = row[g] if g in row else None
    return f"{g}={v}" if g in SEGMENT_CAT else g


models, results, runinfo = {}, [], {}
mlflow.set_registry_uri("databricks-uc")
user = spark.sql("SELECT current_user()").collect()[0][0]
mlflow.set_experiment(f"/Users/{user}/card_offer_propensity")

with mlflow.start_run(run_name="gold_offer_propensity") as run:
    mlflow.log_params({"seed": SEED, "train_campaigns": "2022Q1-2025Q4", "test_campaigns": "2026Q1-2026Q3",
                       "features_cat": ",".join(FULL_CAT), "features_num": ",".join(FULL_NUM), "age_used": False})
    test["score"] = np.nan
    test["score_segment_only"] = np.nan
    for v in VARIANTS:
        tv = train[train["offer_variant"] == v]
        pipe, C = fit_tuned(tv, FULL_CAT, FULL_NUM)
        pipe._train_mean_z = pipe.named_steps["pre"].transform(tv[FULL_CAT + FULL_NUM]).mean(axis=0)
        models[v] = pipe
        seg_pipe, Cs = fit_tuned(tv, SEGMENT_CAT, [])
        seg_strain, Css = fit_tuned(tv, SEGMENT_CAT, STRAIN_NUM)
        m = test["offer_variant"] == v
        test.loc[m, "score"] = pipe.predict_proba(test.loc[m, FULL_CAT + FULL_NUM])[:, 1]
        test.loc[m, "score_segment_only"] = seg_pipe.predict_proba(test.loc[m, SEGMENT_CAT])[:, 1]
        auc_full = roc_auc_score(test.loc[m, "accepted"], test.loc[m, "score"])
        auc_seg = roc_auc_score(test.loc[m, "accepted"], test.loc[m, "score_segment_only"])
        auc_ss = roc_auc_score(test.loc[m, "accepted"], seg_strain.predict_proba(test.loc[m, SEGMENT_CAT + STRAIN_NUM])[:, 1])
        runinfo[v] = {"C_full": C, "C_segment": Cs, "C_segment_strain": Css, "train_rows": int(len(tv)), "test_rows": int(m.sum())}
        mlflow.log_metrics({f"{v}_auc_full": auc_full, f"{v}_auc_segment": auc_seg, f"{v}_auc_segment_strain": auc_ss, f"{v}_C": C})
        results += [(v, "auc_full_model", auc_full, None, None, ""), (v, "auc_segment_only", auc_seg, None, None, ""),
                    (v, "auc_segment_plus_strain", auc_ss, None, None, "")]
        if v == "GAS_GROCERIES":
            gain = auc_ss - auc_seg
            results.append((v, "C2_strain_auc_gain", gain, None, None, "CLAIM" if gain >= 0.01 else "NO CLAIM: no strain effect shown"))
        # full-precision coefficients
        names = pipe.named_steps["pre"].get_feature_names_out()
        coefs = dict(zip([n.split("__", 1)[1] for n in names], map(float, pipe.named_steps["lr"].coef_[0])))
        coefs["intercept"] = float(pipe.named_steps["lr"].intercept_[0])
        mlflow.log_dict(coefs, f"coefficients_{v}.json")

    # ---------------- B1 baseline: cohort rate over the previous 4 campaigns, same offer
    camps = sorted(df["campaign_qtr"].unique())
    key = ["offer_variant", "geo_type", "income_band", "credit_tier"]
    agg = df.groupby(["campaign_qtr"] + key)["accepted"].agg(["sum", "count"]).reset_index()
    overall = df.groupby(["campaign_qtr", "offer_variant"])["accepted"].agg(["sum", "count"]).reset_index()
    b1 = []
    for cq in sorted(test["campaign_qtr"].unique()):
        prev = camps[camps.index(cq) - 4:camps.index(cq)]
        h = agg[agg["campaign_qtr"].isin(prev)].groupby(key)[["sum", "count"]].sum().reset_index()
        o = overall[overall["campaign_qtr"].isin(prev)].groupby("offer_variant")[["sum", "count"]].sum()
        t = test[test["campaign_qtr"] == cq][["offer_id"] + key].merge(h, on=key, how="left")
        t["b1"] = np.where(t["count"].fillna(0) >= 50, t["sum"] / t["count"],
                           t["offer_variant"].map(o["sum"] / o["count"]))
        b1.append(t[["offer_id", "b1"]])
    test = test.merge(pd.concat(b1), on="offer_id")
    test["tiebreak"] = rng.random(len(test))  # fixed-seed tie-break for equal baseline scores

    # ---------------- C1: top 25% acceptance, model vs B1, bootstrap CIs
    def top_rate(order, acc, w, q=0.25):
        ws, ac = w[order], acc[order]
        cw = np.cumsum(ws)
        k = cw <= q * cw[-1]
        return (ws[k] * ac[k]).sum() / ws[k].sum()

    def c1(sub, label):
        tb = sub["tiebreak"].values
        acc = sub["accepted"].values.astype(float)
        sm = np.lexsort((-tb, -sub["score"].values))   # rank once; ties broken by fixed-seed noise
        sb = np.lexsort((-tb, -sub["b1"].values))
        one = np.ones(len(sub))
        rm, rb = top_rate(sm, acc, one), top_rate(sb, acc, one)
        r10m = top_rate(sm, acc, one, 0.10)
        r10b = top_rate(sb, acc, one, 0.10)
        diffs, cdiffs = [], []
        cust = pd.factorize(sub["customer_id"])[0]
        ncust = cust.max() + 1
        for _ in range(1000):
            w = rng.multinomial(len(sub), one / len(sub)).astype(float)
            diffs.append(top_rate(sm, acc, w) - top_rate(sb, acc, w))
            wc = rng.multinomial(ncust, np.ones(ncust) / ncust).astype(float)[cust]
            cdiffs.append(top_rate(sm, acc, wc) - top_rate(sb, acc, wc))
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        clo, chi = np.percentile(cdiffs, [2.5, 97.5])
        claim = lo > 0 and rm >= 0.05
        out = [(label, "C1_top25_rate_model", rm, None, None, ""), (label, "C1_top25_rate_B1", rb, None, None, ""),
               (label, "C1_top25_difference", rm - rb, lo, hi, "CLAIM" if claim else "NO CLAIM: no improvement over the baseline"),
               (label, "C1_top25_difference_customer_clustered", rm - rb, clo, chi, "sensitivity check"),
               (label, "top10_rate_model", r10m, None, None, ""), (label, "top10_rate_B1", r10b, None, None, ""),
               (label, "overall_rate", acc.mean(), None, None, ""), (label, "auc_B1", roc_auc_score(acc, sub["b1"].values), None, None, "")]
        return out

    results += c1(test, "POOLED")
    for v in VARIANTS:
        results += c1(test[test["offer_variant"] == v], v)

    # calibration by decile (pooled)
    test["decile"] = pd.qcut(test["score"].rank(method="first"), 10, labels=False) + 1
    cal = test.groupby("decile").agg(pred=("score", "mean"), actual=("accepted", "mean"), n=("accepted", "size")).reset_index()
    for _, r in cal.iterrows():
        results.append(("POOLED", f"calibration_decile_{int(r['decile']):02d}", float(r["actual"]), float(r["pred"]), None, f"n={int(r['n'])}"))

    # ---------------- C3: suburban middle-income G&G acceptance vs grocery YoY (19 campaigns)
    c3 = df[(df["offer_variant"] == "GAS_GROCERIES") & df["geo_type"].isin(["Suburban", "Exurban"])
            & df["income_band"].isin(["50K_100K", "100K_200K"])].groupby("campaign_qtr").agg(
        rate=("accepted", "mean"), yoy=("grocery_index_yoy_pct", "first")).reset_index()
    rho = float(c3["rate"].rank().corr(c3["yoy"].astype(float).rank()))
    results.append(("GAS_GROCERIES", "C3_spearman_rho", rho, None, None,
                    ("CLAIM: consistent with grocery prices" if rho >= 0.5 else "NO CLAIM: not consistent with grocery prices") + f" (n={len(c3)} campaigns)"))

    # ---------------- C4: cohorts above 5% in the test campaigns
    cells = test.groupby(key)["accepted"].agg(["sum", "count"]).reset_index()
    c4 = cells[(cells["count"] >= 200) & (cells["sum"] / cells["count"] >= 0.05)]
    results.append(("POOLED", "C4_cohorts_above_5pct", float(len(c4)), None, None,
                    f"of {int((cells['count'] >= 200).sum())} cells with >=200 test offers; " +
                    "; ".join(f"{r.offer_variant}/{r.geo_type}/{r.income_band}/{r.credit_tier} {r['sum'] / r['count']:.4f} (n={r['count']})" for _, r in c4.iterrows())[:900]))

    # ---------------- Fair-lending check: share of each age group in the model's top 25%
    cut = test["score"].quantile(0.75)
    sel = test.assign(top=test["score"] >= cut).groupby("age_group")["top"].mean()
    for g, sr in sel.items():
        ratio = sr / sel.max()
        results.append(("POOLED", f"fairness_selection_ratio_{g}", float(ratio), float(sr), None, "FLAG (< 0.8)" if ratio < 0.8 else "ok"))

    for (scope, measure, value, lo, hi, note) in results:
        if value is not None and np.isfinite(value):
            mlflow.log_metric(f"{scope}_{measure}"[:250].replace("+", "plus"), float(value))

    # ---------------- register one model that routes by offer variant
    class OfferPropensity(mlflow.pyfunc.PythonModel):
        def __init__(self, pipes):
            self.pipes = pipes

        def predict(self, context, model_input):
            out = np.full(len(model_input), np.nan)
            for v, p in self.pipes.items():
                m = (model_input["offer_variant"] == v).values
                if m.any():
                    out[m] = p.predict_proba(model_input.loc[m, FULL_CAT + FULL_NUM])[:, 1]
            return out

    sample = test[["offer_variant"] + FULL_CAT + FULL_NUM].head(20)
    info = mlflow.pyfunc.log_model(
        name="model", python_model=OfferPropensity(models), input_example=sample,
        signature=infer_signature(sample, OfferPropensity(models).predict(None, sample)),
        registered_model_name=f"{S}.gold_offer_propensity", pip_requirements=["scikit-learn", "pandas", "numpy"])
    run_id = run.info.run_id

# ---------------- write test scores and eval results
comp_rows = []
for v in VARIANTS:
    m = test["offer_variant"] == v
    comp, base = components(models[v], test.loc[m, FULL_CAT + FULL_NUM], FULL_CAT, FULL_NUM)
    sub = test.loc[m].copy()
    sub["base_logit"] = base
    sub["components"] = [dict((g, float(comp[g][i])) for g in comp) for i in range(m.sum())]
    comp_rows.append(sub)
ts = pd.concat(comp_rows)


def drivers(row):
    top = sorted(row["components"].items(), key=lambda kv: -kv[1])[:3]
    return [f"{label_for(g, row)} (+{round(100 * c)} pts)" if c >= 0 else f"{label_for(g, row)} ({round(100 * c)} pts)" for g, c in top]


ts["top_drivers"] = ts.apply(drivers, axis=1)
ts["points"] = ts["components"].apply(lambda d: {k: int(round(100 * v)) for k, v in d.items()})
cols = ["offer_id", "campaign_qtr", "offer_variant", "customer_id", "geo_type", "income_band", "credit_tier", "age_group",
        "score", "score_segment_only", "b1", "accepted", "base_logit", "components", "points", "top_drivers"]
spark.createDataFrame(ts[cols].rename(columns={"b1": "baseline_b1"})).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.ml_test_scores")
res = pd.DataFrame(results, columns=["scope", "measure", "value", "ci_low_or_pred", "ci_high", "note"])
res["model_run_id"], res["model_version"] = run_id, int(info.registered_model_version)
spark.createDataFrame(res).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.ml_eval_results")

# ---------------- next campaign: score every eligible customer for both offers
nx = spark.table(f"{S}.gold_scoring_features").toPandas()
nx["campaign_quarter"] = nx["campaign_quarter"].astype(str)
nx["digital_active"] = nx["digital_active"].astype(float)
for c in FULL_NUM:
    nx[c] = pd.to_numeric(nx[c], errors="coerce").astype(float)
nx = nx[nx["credit_tier"].isin(["SP", "PR", "NP"]) & nx["income_band"].notna()]
parts = []
for v in VARIANTS:
    p = nx.copy()
    p["offer_variant"] = v
    p["score"] = models[v].predict_proba(p[FULL_CAT + FULL_NUM])[:, 1]
    comp, base = components(models[v], p[FULL_CAT + FULL_NUM], FULL_CAT, FULL_NUM)
    p["base_logit"] = base
    p["components"] = [dict((g, float(comp[g][i])) for g in comp) for i in range(len(p))]
    parts.append(p)
sc = pd.concat(parts, ignore_index=True)
sc["top_drivers"] = sc.apply(drivers, axis=1)
sc["points"] = sc["components"].apply(lambda d: {k: int(round(100 * v)) for k, v in d.items()})
sc["model_version"] = int(info.registered_model_version)
keep = ["campaign_cd", "customer_id", "offer_variant", "geo_type", "banking_region", "income_band", "credit_tier", "score",
        "base_logit", "components", "points", "top_drivers", "model_version"]
spark.createDataFrame(sc[keep]).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{S}.ml_offer_scores")

# Cohort roll-up lives in src/ai/cohort_scores.py (separate task; reads ml_offer_scores).

summary = {"run_id": run_id, "model": f"{S}.gold_offer_propensity", "model_version": int(info.registered_model_version),
           "train_rows": int(len(train)), "test_rows": int(len(test)), "scored_customers": int(len(nx)), "tuning": runinfo,
           "claims": {r[1]: r[5] for r in results if r[5].startswith(("CLAIM", "NO CLAIM"))}}
print(json.dumps(summary, default=str))
