"""Collect P01 evidence (file inventory, file samples, generator and verifier run
summaries) and render evidence/00_answer_key.md from the generator's answer key.

Usage: python3 tools/collect_p01.py --profile febar --run_id <card_offer_seed run id>
Reads only; prints nothing secret. Workspace host names are not written to evidence.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--run_id", required=True)
ap.add_argument("--catalog", default="c360_bank")
ap.add_argument("--schema", default="card_offer_analysis")
a = ap.parse_args()
ROOT = f"dbfs:/Volumes/{a.catalog}/{a.schema}"


def cli(*args):
    r = subprocess.run(["databricks", *args, "--profile", a.profile], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"CLI failed: {' '.join(args)}\n{r.stderr[-500:]}")
    return r.stdout


def cli_json(*args):
    t = cli(*args, "-o", "json")
    i = min([k for k in (t.find("["), t.find("{")) if k >= 0])
    return json.loads(t[i:])


def ls(path):
    try:
        return cli_json("fs", "ls", path, "--long", "--absolute")
    except SystemExit:
        return []


now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

# ---------------- inventory ----------------
inv = [f"# P01 Data inventory\nCollected {now} with `databricks fs ls` (read-only).\n",
       "Volume / system / period: files, bytes (data files + MANIFEST_*.json)\n"]
totals = {}
for vol in ["landing", "holdback"]:
    for sysdir in ls(f"{ROOT}/{vol}"):
        if not sysdir.get("is_directory"):
            continue
        system = sysdir["name"].rstrip("/").split("/")[-1]
        rows = []
        for per in ls(sysdir["name"]):
            if per.get("is_directory"):
                fs = [f for f in ls(per["name"]) if not f.get("is_directory")]
                rows.append((per["name"].rstrip("/").split("/")[-1], len(fs), sum(int(f.get("size", 0)) for f in fs)))
            else:
                rows.append((per["name"].split("/")[-1], 1, int(per.get("size", 0))))
        n = sum(r[1] for r in rows)
        b = sum(r[2] for r in rows)
        totals[(vol, system)] = (n, b)
        inv.append(f"\n## {vol}/{system}: {n} files, {b/1e6:.1f} MB")
        line = []
        for p, k, s in rows:
            line.append(f"{p} {k}f {s/1e6:.2f}MB")
        for i in range(0, len(line), 4):
            inv.append("  " + " | ".join(line[i:i + 4]))
inv.append(f"\nTOTAL: {sum(v[0] for v in totals.values())} files, {sum(v[1] for v in totals.values())/1e6:.1f} MB")
open("evidence/P01_data_inventory.txt", "w").write("\n".join(inv) + "\n")

# ---------------- samples ----------------
SAMPLES = [
    ("landing/ecif/2026Q1", "ECIF_PARTY_DELTA_20260331.csv", 4),
    ("landing/core_deposit/2026Q1", "DEP_ACCT_20260331.csv", 4),
    ("landing/core_deposit/2026Q1", "DEP_BAL_SNAP_20260331.csv", 4),
    ("landing/core_deposit/2025Q2", "MANIFEST_CORE_DEPOSIT_2025Q2.json", 20),
    ("landing/digital/2026Q1", "digital_activity_20260331.jsonl", 3),
    ("landing/campaign_offer/2026Q1", "GOLD_OFFER_DROP_GLD-2026Q1.csv", 4),
    ("landing/campaign_offer/2023Q4", "GOLD_OFFER_DROP_GLD-2023Q4.csv", 3),
    ("landing/campaign_response/2026Q1", None, 4),
    ("landing/campaign_response/2024Q2", "MANIFEST_CAMPAIGN_TOOL_2024Q2.json", 20),
    ("landing/vendor_report/2026Q1", "vendor_cohort_report_GLD-2026Q1.json", 14),
    ("landing/cpi_food", "CUUR0300SAF11.csv", 4),
    ("landing/ref", "branch_zip_region.csv", 4),
    ("landing/ref", "offer_code_map.csv", 5),
]
smp = [f"# P01 File samples\nCollected {now} with `databricks fs cat` (first lines of each file, as delivered; synthetic names, emails and street addresses shown as <masked>).\n"]
for folder, name, n in SAMPLES:
    if name is None:
        name = [f["name"].split("/")[-1] for f in ls(f"{ROOT}/{folder}") if f["name"].endswith(".csv")][0]
    text = cli("fs", "cat", f"{ROOT}/{folder}/{name}")
    rows_ = text.splitlines()[:n]
    if name.startswith("ECIF_PARTY_DELTA"):  # synthetic, but shown masked: name, email, street address
        hdr = rows_[0].split("|")
        idx = [hdr.index(c) for c in ("FIRST_NM", "LAST_NM", "EMAIL_ADDR", "ADDR_LINE_1")]
        rows_ = [rows_[0]] + ["|".join("<masked>" if i in idx else v for i, v in enumerate(r.split("|"))) for r in rows_[1:]]
    head = "\n".join(rows_)
    smp.append(f"\n## {folder}/{name}\n```\n{head[:900]}\n```")
open("evidence/P01_file_samples.txt", "w").write("\n".join(smp) + "\n")

# ---------------- run summaries ----------------
run = cli_json("jobs", "get-run", a.run_id)
out = [f"# P01 Generator run\nCollected {now}. Job `card_offer_seed`, run {a.run_id}: "
       f"{run['state'].get('result_state')} ({run['state'].get('life_cycle_state')})\n"]
for t in run["tasks"]:
    o = cli_json("jobs", "get-run-output", str(t["run_id"]))
    logs = (o.get("logs") or "").strip().splitlines()
    summary = json.loads(logs[-1]) if logs else {}
    secs = (t.get("execution_duration") or 0) / 1000
    out.append(f"\n## Task {t['task_key']}: {t['state'].get('result_state')}, {secs:.0f}s")
    if t["task_key"] == "generate":
        ak = summary.get("answer_key", {})
        out.append(f"files written: {summary.get('files')}; rows by system: {json.dumps(summary.get('rows'))}")
        out.append(f"ecif: {json.dumps(ak.get('ecif'))}\ncore_deposit: {json.dumps(ak.get('core_deposit'))}\ndigital: {json.dumps(ak.get('digital'))}")
        open("/tmp/card_offer_answer_key.json", "w").write(json.dumps(ak))
    else:
        out.append(f"all_match: {summary.get('all_match')}; checks passed {summary.get('checks_passed')} of {summary.get('checks')}")
        for k, c in summary.get("details", {}).items():
            out.append(f"  {'OK ' if c['match'] else 'BAD'} {k}: expected {json.dumps(c['expected'])} | from files {json.dumps(c['actual'])}")
open("evidence/P01_generator_run.txt", "w").write("\n".join(out) + "\n")

# ---------------- answer key ----------------
ak = json.load(open("/tmp/card_offer_answer_key.json"))
dq, b = ak["data_quality"], ak["business"]
pct = lambda x: f"{100 * x:.1f}%"
md = f"""# Answer Key (planted findings)

Generated by `src/data/generate.py` (seed {ak['seed']}), job run {a.run_id}; every count below was recomputed from the delivered files by `src/data/verify_answer_key.py` (see `P01_generator_run.txt`). Mechanism and rationale: `DATA_DESIGN.md`. Periods {', '.join(ak['holdback_periods'])} are held back in the `holdback` volume until released.

## Data quality findings
| # | Finding | Count | How to recognise it |
|---|---|---|---|
| a | Duplicate ECIF parties | {dq['a_duplicate_parties']:,} extra party IDs; {dq['a_accounts_under_duplicate_party']:,} accounts held under a duplicate | Same first and last name, birth date and street address (after trim and upper-case) with more than one `PARTY_ID` |
| b | Deposit accounts with no matching party | {dq['b_orphan_accounts']:,} | `CAST(CIF_NBR AS BIGINT)` not in any `PARTY_ID` |
| c | Re-sent response file | {dq['c_resent_rows']:,} duplicate rows | `campaign_response/2024Q2/*_RESEND.csv` repeats every `resp_id` |
| d | Offer codes renamed from 2024Q1; unknown code | {dq['d_offers_old_codes']:,} old-code offers, {dq['d_offers_new_codes']:,} new-code; {dq['d_offers_unknown_code_GLD_XX']} with `GLD_XX` | `offer_cd` not in `ref/offer_code_map.csv` |
| e | Responses for offers that do not exist; responses before the drop date | {dq['e_responses_unknown_offer']} and {dq['e_responses_before_drop']} | No matching `offer_id`; `resp_dt < drop_dt` |
| f | City spelling variants; city not in the reference | {dq['f_persons_city_variant']:,} persons; {dq['f_persons_unmapped_city']} persons (Morrisville, 27560) | Trimmed `CITY_NM` not in `ref/branch_zip_region.csv`; ZIP not in the reference |
| g | Balance file short of its manifest | {dq['g_balance_rows_short_of_manifest']:,} rows in {dq['g_balance_period']} | `MANIFEST_CORE_DEPOSIT_2025Q2.json` record count minus rows in `DEP_BAL_SNAP_20250630.csv` |
| late | Digital rows delivered a quarter late | {dq['late_digital_rows_2025Q4_in_2026Q1_file']:,} | `periodEnd` = 2025-12-31 inside the 2026Q1 file |
| public | Missing month in the BLS series | 1 | October 2025 value is `-` |

Everyday messiness (not findings): {ak['ecif']['missing_income_rows']:,} ECIF rows with no income, {ak['ecif']['missing_credit_rows']:,} with no credit score, trailing spaces, mixed-case emails, ZIP+4.

## Business findings
Valid offers {b['offers_total_valid']:,}; valid accepts {b['accepts_total_valid']:,} (ACCEPTED, known offer and code, response on or after the drop date).

| # | Finding | Value in the files |
|---|---|---|
| F1 | Overall acceptance near the 3% breakeven | {pct(b['overall_rate'])} overall; campaigns range {pct(b['campaign_rate_min'])} to {pct(b['campaign_rate_max'])} |
| F2 | Q1 and Q2 campaigns accept more | {', '.join(f"{k} {pct(v)}" for k, v in b['F2_rate_by_quarter_of_year'].items())} |
| F3 | Strain cohort Gas and Groceries rate rises every year (Q2 to Q2: 7.5% in 2022 to 21.5% in 2026) | Q2 campaigns: {', '.join(f"{k} {pct(v)}" for k, v in b['F3_cohort_gg_rate_q2_by_year'].items())}; yearly average: {', '.join(f"{k} {pct(v)}" for k, v in b['F3_cohort_gg_rate_by_year'].items())} |
| F4 | The vendor under-targets that cohort | {pct(b['F4_cohort_share_of_offers'])} of offers; only {pct(b['F4_cohort_share_gg_within_cohort'])} of those are Gas and Groceries |
| F5 | Travel and Dining niche, flat | {', '.join(f"{k} {pct(v)}" for k, v in b['F5_niche_td_rate_by_year'].items())} |
| F7 | One-off spikes above 5% (no mechanism) | {len(b['F7_spikes'])} spikes, see table below |
| F6 | No age effect planted | {b['F6_age_in_acceptance_rule']} |

F7 spikes (campaign, cell, offers, rate): {'; '.join(f"{x['campaign']} {x['geo_type']}/{x['income_band']}/{x['credit_tier']}/{x['offer']} {x['offers']} {pct(x['rate'])}" for x in b['F7_spikes'])}.

Cohort definitions: F3 = {ak['cohort_definitions']['F3_cohort']}. F5 = {ak['cohort_definitions']['F5_niche']}. Geography comes from the ECIF ZIP via `ref/branch_zip_region.csv`; income band and credit tier from the offer file (at selection).
"""
open("evidence/00_answer_key.md", "w").write(md)
print(json.dumps({"inventory_systems": len(totals), "files": sum(v[0] for v in totals.values()),
                  "evidence": ["00_answer_key.md", "P01_data_inventory.txt", "P01_file_samples.txt", "P01_generator_run.txt"]}))
