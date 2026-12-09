"""Recompute every planted count from the FILES (both volumes) and compare with the
generator's answer key. Independent of the generator's in-memory state: it only reads
what a source system delivered. Prints a JSON summary; fails if any check mismatches."""

import argparse
import glob
import json
import os

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--out_root", default=None)
args = ap.parse_args()
ROOT = args.out_root or f"/Volumes/{args.catalog}/{args.schema}"
VOLS = [f"{ROOT}/landing", f"{ROOT}/holdback"]
ak = json.load(open(f"{ROOT}/holdback/_meta/answer_key.json"))


def files(system, pattern):
    out = []
    for v in VOLS:
        out += sorted(glob.glob(f"{v}/{system}/*/{pattern}"))
    return out


def read_all(system, pattern, **kw):
    parts = []
    for f in files(system, pattern):
        if f.endswith(".jsonl"):
            df = pd.read_json(f, lines=True, dtype=False)
        else:
            df = pd.read_csv(f, dtype=str, keep_default_na=False, **kw)
        df["_file"] = os.path.basename(f)
        df["_period"] = f.split("/")[-2]
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


checks = {}


def check(name, expected, actual):
    checks[name] = {"expected": expected, "actual": actual, "match": expected == actual}


ecif = read_all("ecif", "ECIF_PARTY_DELTA_*.csv", sep="|")
ecif["_pkey"] = (ecif["FIRST_NM"].str.strip().str.upper() + "|" + ecif["LAST_NM"].str.strip().str.upper() + "|"
                 + ecif["BIRTH_DT"] + "|" + ecif["ADDR_LINE_1"].str.strip().str.upper())
ids_per_person = ecif.groupby("_pkey")["PARTY_ID"].nunique()
dq = ak["data_quality"]
check("a_duplicate_parties", dq["a_duplicate_parties"], int((ids_per_person - 1).sum()))
check("ecif_rows_total", ak["ecif"]["rows_total"], int(len(ecif)))
check("ecif_missing_income_rows", ak["ecif"]["missing_income_rows"], int((ecif["HH_INCOME_AMT"] == "").sum()))
check("ecif_missing_credit_rows", ak["ecif"]["missing_credit_rows"], int((ecif["CREDIT_SCORE"] == "").sum()))

ref = pd.read_csv(f"{ROOT}/landing/ref/branch_zip_region.csv", dtype=str)
canon = set(ref["CITY_NM"])
first_party = ecif.sort_values("PARTY_ID").drop_duplicates("_pkey")
city = first_party["CITY_NM"].str.strip()
zip5 = first_party["POSTAL_CD"].str[:5]
check("f_persons_unmapped_city", dq["f_persons_unmapped_city"], int((~zip5.isin(set(ref["POSTAL_CD"]))).sum()))
check("f_persons_city_variant", dq["f_persons_city_variant"],
      int((~city.isin(canon) & zip5.isin(set(ref["POSTAL_CD"]))).sum()))

acct = read_all("core_deposit", "DEP_ACCT_*.csv")
parties = set(ecif["PARTY_ID"].astype(int))
acct_ids = acct.drop_duplicates("ACCT_NBR")
check("b_orphan_accounts", dq["b_orphan_accounts"], int((~acct_ids["CIF_NBR"].astype(int).isin(parties)).sum()))
dup_ids = set(ecif.groupby("_pkey")["PARTY_ID"].apply(lambda s: sorted(s.unique())[1:]).explode().dropna().astype(int))
check("a_accounts_under_duplicate_party", dq["a_accounts_under_duplicate_party"],
      int(acct_ids["CIF_NBR"].astype(int).isin(dup_ids).sum()))

mismatch = []
for v in VOLS:
    for m in sorted(glob.glob(f"{v}/*/*/MANIFEST_*.json")):
        man = json.load(open(m))
        d = os.path.dirname(m)
        for f in man["files"]:
            p = f"{d}/{f['file']}"
            n = sum(1 for _ in open(p)) - (0 if p.endswith(".jsonl") else 1) if not p.endswith(".json") else f["record_count"]
            if n != f["record_count"]:
                mismatch.append({"file": f["file"], "manifest": f["record_count"], "actual": n})
check("g_manifest_mismatches", [{"period": dq["g_balance_period"], "short": dq["g_balance_rows_short_of_manifest"]}],
      [{"period": x["file"].split("_")[-1][:4] + "Q" + str((int(x["file"].split("_")[-1][4:6]) - 1) // 3 + 1),
        "short": x["manifest"] - x["actual"]} for x in mismatch])

dig = read_all("digital", "digital_activity_*.jsonl")
qend = {p: str(pd.Period(p, "Q").end_time.date()) for p in dig["_period"].unique()}
check("late_digital_rows", dq["late_digital_rows_2025Q4_in_2026Q1_file"],
      int((dig["periodEnd"] != dig["_period"].map(qend)).sum()))

off = read_all("campaign_offer", "GOLD_OFFER_DROP_*.csv")
resp = read_all("campaign_response", "GOLD_OFFER_RESP_*.csv")
resend = resp[resp["_file"].str.endswith("_RESEND.csv")]
check("c_resent_rows", dq["c_resent_rows"], int(len(resend)))
resp1 = resp[~resp["_file"].str.endswith("_RESEND.csv")]
cmap = pd.read_csv(f"{ROOT}/landing/ref/offer_code_map.csv", dtype=str)
check("d_offers_unknown_code_GLD_XX", dq["d_offers_unknown_code_GLD_XX"], int((~off["offer_cd"].isin(cmap["offer_cd"])).sum()))
check("d_offers_old_codes", dq["d_offers_old_codes"], int(off["offer_cd"].isin(["GLD_GG", "GLD_TD"]).sum()))
check("d_offers_new_codes", dq["d_offers_new_codes"], int(off["offer_cd"].isin(["GOLD_GAS_GROC", "GOLD_TRVL_DINE"]).sum()))
check("e_responses_unknown_offer", dq["e_responses_unknown_offer"], int((~resp1["offer_id"].isin(off["offer_id"])).sum()))
j = resp1.merge(off[["offer_id", "drop_dt"]], on="offer_id")
check("e_responses_before_drop", dq["e_responses_before_drop"], int((j["resp_dt"] < j["drop_dt"]).sum()))

# Business findings, recomputed from files with the published definitions
geo = dict(zip(ref["POSTAL_CD"], ref["GEO_TYPE"]))
person_geo = first_party.assign(z5=zip5).set_index("PARTY_ID")["z5"].map(geo)
v = off.merge(cmap[["offer_cd", "offer_variant"]], on="offer_cd")
good = j[(j["resp_status_cd"] == "ACCEPTED") & (j["resp_dt"] >= j["drop_dt"])]
v["acc"] = v["offer_id"].isin(set(good["offer_id"]))
v["geo"] = v["cust_ref"].map(person_geo)
v["cohort"] = (v["geo"].isin(["Suburban", "Exurban"]) & v["income_band_at_select"].isin(["50K_100K", "100K_200K"])
               & v["credit_tier_at_select"].isin(["PR", "SP"]))
v["camp"] = v["campaign_cd"].str[4:]
v["year"] = v["camp"].str[:4]
b = ak["business"]
check("offers_total_valid", b["offers_total_valid"], int(len(v)))
check("accepts_total_valid", b["accepts_total_valid"], int(v["acc"].sum()))
check("overall_rate", b["overall_rate"], round(float(v["acc"].mean()), 4))
cg = v[v["cohort"] & (v["offer_variant"] == "GAS_GROCERIES")]
check("F3_cohort_gg_rate_by_year", b["F3_cohort_gg_rate_by_year"],
      {k: round(float(x), 4) for k, x in cg.groupby("year")["acc"].mean().items()})
check("F3_cohort_gg_rate_2026Q2", b["F3_cohort_gg_rate_2026Q2"], round(float(cg[cg["camp"] == "2026Q2"]["acc"].mean()), 4))
check("F3_cohort_gg_rate_2022Q2", b["F3_cohort_gg_rate_2022Q2"], round(float(cg[cg["camp"] == "2022Q2"]["acc"].mean()), 4))
check("F3_cohort_gg_rate_q2_by_year", b["F3_cohort_gg_rate_q2_by_year"], {k[:4]: round(float(x), 4) for k, x in cg.groupby("camp")["acc"].mean().items() if k.endswith("Q2")})
check("F4_cohort_share_of_offers", b["F4_cohort_share_of_offers"], round(float(v["cohort"].mean()), 4))

sp_actual = []
for sp in b["F7_spikes"]:
    vv = "GAS_GROCERIES" if sp["offer"] == "GAS_GROCERIES" else "TRAVEL_DINING"
    cell = v[(v["camp"] == sp["campaign"]) & (v["geo"] == sp["geo_type"]) & (v["income_band_at_select"] == sp["income_band"])
             & (v["credit_tier_at_select"] == sp["credit_tier"]) & (v["offer_variant"] == vv)]
    sp_actual.append(round(float(cell["acc"].mean()), 4))
check("F7_spike_rates", [sp["rate"] for sp in b["F7_spikes"]], sp_actual)
check("F7_spikes_above_5pct", len(b["F7_spikes"]), sum(r >= 0.05 for r in sp_actual))

ok = all(c["match"] for c in checks.values())
print(json.dumps({"all_match": ok, "checks_passed": sum(c["match"] for c in checks.values()), "checks": len(checks),
                  "details": checks}, default=str))
if not ok:
    raise SystemExit("answer key mismatch: " + ", ".join(k for k, c in checks.items() if not c["match"]))
