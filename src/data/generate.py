"""Synthetic source-system exports for Arkterus Bank (fictional), Gold Card Offer Analysis.

Writes quarterly files, exactly as each source system would export them, to
/Volumes/<catalog>/<schema>/landing/<system>/<YYYYQn>/ and the held-back periods
(2026Q2, 2026Q3) to /Volumes/<catalog>/<schema>/holdback/<system>/<YYYYQn>/.

Everything is deterministic: a fixed seed for distributions and hash-based selection
for planted findings, so counts are identical on every rerun. Each period folder is
fully overwritten on rerun. The answer key (planted counts) is written to
holdback/_meta/answer_key.json and printed as the run summary.

The only real data is the public BLS CPI series (food at home, South region),
which drives the hidden household cash-flow strain. See DATA_DESIGN.md.
"""

import argparse
import csv
import hashlib
import json
import os
import shutil
from datetime import date, timedelta

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------------------
# Parameters
# --------------------------------------------------------------------------------------
ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--seed", type=int, default=20261209)
ap.add_argument("--cpi_path", required=True)
ap.add_argument("--out_root", default=None, help="override /Volumes root (local testing)")
ap.add_argument("--scale", type=float, default=1.0, help="population scale (local testing)")
args = ap.parse_args()

ROOT = args.out_root or f"/Volumes/{args.catalog}/{args.schema}"
LANDING = f"{ROOT}/landing"
HOLD = f"{ROOT}/holdback"
HOLDBACK_PERIODS = {"2026Q2", "2026Q3"}
SEED = args.seed
rng = np.random.default_rng(SEED)

N_INITIAL = int(255_000 * args.scale)
N_NEW = int(45_000 * args.scale)
N = N_INITIAL + N_NEW
OFFERS_PER_CAMPAIGN = int(20_000 * args.scale)
N_COHORT_OFFERS = int(1_400 * args.scale)        # F4: vendor under-targets the strain cohort (7%)
N_COHORT_GG = int(600 * args.scale)               # F4: only 600 of those get Gas and Groceries
N_NICHE_OFFERS = int(1_500 * args.scale)
N_ORPHAN_ACCTS = int(2_400 * args.scale)          # b
N_UNKNOWN_CODE = int(50 * args.scale)              # d
N_FAKE_OFFER_RESP = int(150 * args.scale)          # e
N_EARLY_RESP = int(100 * args.scale)               # e
N_UNMAPPED_CITY = int(40 * args.scale)             # f
N_BAL_SHORT = int(1_200 * args.scale)              # g
N_LATE_DIGITAL = int(9_000 * args.scale)           # late records
DUP_RATE = 0.03                                    # a
CITY_VARIANT_RATE = 0.02                           # f

WAGE_GROWTH = 0.035
SEASON = {1: 1.15, 2: 1.25, 3: 0.90, 4: 0.85}      # F2
COHORT_TARGET_2022Q2 = 0.075                       # F3 (Q2 to Q2, like-for-like)
COHORT_TARGET_2026Q2 = 0.215                       # F3
ANCHORS = {"2022Q2", "2026Q2"}                     # exact on these campaigns; others get small noise
PATH_NOISE_SD = 0.04
# Episodic spikes (no mechanism): one campaign, one cell outside the story cohort and the
# niche. Cell = the largest (income band, credit tier) for that geography and offer that
# campaign; it must hold at least SPIKE_MIN_OFFERS offers. Accept count set to hit the rate.
SPIKE_MIN_OFFERS = int(250 * args.scale)
SPIKES = [  # campaign, geography, offer, rate
    ("2022Q1", "Suburban", "GG", 0.064), ("2022Q2", "Suburban", "GG", 0.079), ("2022Q3", "Suburban", "GG", 0.061),
    ("2023Q1", "Suburban", "TD", 0.072), ("2023Q2", "Small City", "GG", 0.068), ("2023Q4", "Suburban", "GG", 0.063),
    ("2024Q2", "Urban", "TD", 0.066), ("2024Q3", "Small City", "TD", 0.062), ("2025Q1", "Suburban", "GG", 0.084),
    ("2025Q2", "Suburban", "TD", 0.069), ("2025Q4", "Urban", "GG", 0.060), ("2026Q1", "Suburban", "GG", 0.074),
]

# --------------------------------------------------------------------------------------
# Calendar
# --------------------------------------------------------------------------------------
QUARTERS = [(y, q) for y in range(2021, 2027) for q in range(1, 5) if (y, q) <= (2026, 3)]
QLABEL = [f"{y}Q{q}" for y, q in QUARTERS]
NQ = len(QUARTERS)


def q_start(y, q):
    return date(y, 3 * q - 2, 1)


def q_end(y, q):
    nxt = date(y + 1, 1, 1) if q == 4 else date(y, 3 * q + 1, 1)
    return nxt - timedelta(days=1)


QSTART = [q_start(*k) for k in QUARTERS]
QEND = [q_end(*k) for k in QUARTERS]
CAMPAIGN_IDX = [i for i, (y, q) in enumerate(QUARTERS) if y >= 2022]
EPOCH = date(1970, 1, 1)


def d2i(d):
    return (d - EPOCH).days


def i2s(arr):
    """int days since epoch -> 'YYYY-MM-DD' strings"""
    return pd.to_datetime(np.asarray(arr, dtype="int64"), unit="D").strftime("%Y-%m-%d")


QEND_I = np.array([d2i(d) for d in QEND])
QSTART_I = np.array([d2i(d) for d in QSTART])
LAST_DAY = QEND_I[-1]


def hash_u(keys, salt):
    """Deterministic uniform [0,1) per key, independent of the RNG stream."""
    out = np.empty(len(keys))
    for i, k in enumerate(keys):
        h = hashlib.md5(f"{salt}:{k}".encode()).hexdigest()
        out[i] = int(h[:12], 16) / 16 ** 12
    return out


def lowest_n(keys, salt, n):
    """Indices of the n keys with the smallest hash (exact, stable count)."""
    u = hash_u(keys, salt)
    return np.argsort(u, kind="stable")[:n]


# --------------------------------------------------------------------------------------
# Public data: BLS CPI-U food at home, South (real values) -> hidden strain driver
# --------------------------------------------------------------------------------------
cpi = pd.read_csv(args.cpi_path, dtype=str)
cpi_vals = {}
for _, r in cpi.iterrows():
    if r["value"].strip() != "-":
        cpi_vals[(int(r["year"]), int(r["period"][1:]))] = float(r["value"])


def cpi_q(y, q):
    v = [cpi_vals[(y, m)] for m in range(3 * q - 2, 3 * q + 1) if (y, m) in cpi_vals]
    return sum(v) / len(v)


base_cpi = cpi_q(2021, 1)
pressure, cum = [], 0.0
for i, (y, q) in enumerate(QUARTERS):
    p = cpi_q(y, q) / base_cpi / (1 + WAGE_GROWTH) ** (i / 4) - 1
    cum += max(p, 0.0)
    pressure.append(p)
    if i == 0:
        cum_list = [cum]
    else:
        cum_list.append(cum)
CN = np.array(cum_list) / cum_list[-1]  # cumulative grocery pressure, 0..1

# Solve cohort base path b_q = alpha + beta * CN_q so that the 2022 mean of b_q*season
# is 7.5% and b_2026Q2 * season(Q2) is 21.5%.
i22q2 = QLABEL.index("2022Q2")
i26q2 = QLABEL.index("2026Q2")
A = np.array([[SEASON[2], SEASON[2] * CN[i22q2]], [SEASON[2], SEASON[2] * CN[i26q2]]])
ALPHA, BETA = np.linalg.solve(A, [COHORT_TARGET_2022Q2, COHORT_TARGET_2026Q2])

# --------------------------------------------------------------------------------------
# Reference data: real NC ZIP codes (public geography), invented branches
# --------------------------------------------------------------------------------------
ZIPS = [
    # zip, city, geo_type, region, home branch
    ("27601", "Raleigh", "Urban", "Triangle Central", "101"), ("27603", "Raleigh", "Urban", "Triangle Central", "101"),
    ("27604", "Raleigh", "Urban", "Triangle Central", "101"), ("27610", "Raleigh", "Urban", "Triangle Central", "101"),
    ("27605", "Raleigh", "Urban", "Triangle Central", "102"), ("27607", "Raleigh", "Urban", "Triangle Central", "102"),
    ("27608", "Raleigh", "Urban", "Triangle Central", "102"), ("27609", "Raleigh", "Urban", "Triangle Central", "103"),
    ("27612", "Raleigh", "Suburban", "North Wake", "103"), ("27615", "Raleigh", "Suburban", "North Wake", "103"),
    ("27613", "Raleigh", "Suburban", "North Wake", "104"), ("27614", "Raleigh", "Suburban", "North Wake", "104"),
    ("27617", "Raleigh", "Suburban", "North Wake", "104"),
    ("27701", "Durham", "Urban", "Durham-Orange-Chatham", "105"), ("27703", "Durham", "Urban", "Durham-Orange-Chatham", "105"),
    ("27704", "Durham", "Urban", "Durham-Orange-Chatham", "105"), ("27705", "Durham", "Urban", "Durham-Orange-Chatham", "106"),
    ("27707", "Durham", "Urban", "Durham-Orange-Chatham", "106"), ("27713", "Durham", "Suburban", "Durham-Orange-Chatham", "106"),
    ("27514", "Chapel Hill", "Small City", "Durham-Orange-Chatham", "117"),
    ("27516", "Chapel Hill", "Small City", "Durham-Orange-Chatham", "117"),
    ("27517", "Chapel Hill", "Small City", "Durham-Orange-Chatham", "118"),
    ("27312", "Pittsboro", "Rural", "Durham-Orange-Chatham", "112"), ("27559", "Moncure", "Rural", "Durham-Orange-Chatham", "112"),
    ("27511", "Cary", "Suburban", "Southwest Wake", "107"), ("27513", "Cary", "Suburban", "Southwest Wake", "107"),
    ("27518", "Cary", "Suburban", "Southwest Wake", "108"), ("27519", "Cary", "Suburban", "Southwest Wake", "108"),
    ("27502", "Apex", "Suburban", "Southwest Wake", "109"), ("27523", "Apex", "Suburban", "Southwest Wake", "109"),
    ("27539", "Apex", "Suburban", "Southwest Wake", "109"), ("27540", "Holly Springs", "Suburban", "Southwest Wake", "110"),
    ("27526", "Fuquay-Varina", "Exurban", "Southwest Wake", "111"), ("27562", "New Hill", "Rural", "Southwest Wake", "109"),
    ("27587", "Wake Forest", "Suburban", "North Wake", "113"),
    ("27529", "Garner", "Suburban", "East Wake-Johnston", "115"), ("27592", "Willow Spring", "Rural", "East Wake-Johnston", "111"),
    ("27520", "Clayton", "Exurban", "East Wake-Johnston", "116"), ("27527", "Clayton", "Exurban", "East Wake-Johnston", "116"),
]
BRANCHES = [
    ("101", "Raleigh Downtown", "Raleigh", "27601"), ("102", "Raleigh Five Points", "Raleigh", "27608"),
    ("103", "Raleigh Midtown", "Raleigh", "27609"), ("104", "Raleigh Brier Creek", "Raleigh", "27617"),
    ("105", "Durham Downtown", "Durham", "27701"), ("106", "Durham South", "Durham", "27713"),
    ("107", "Cary Central", "Cary", "27511"), ("108", "Cary West", "Cary", "27519"),
    ("109", "Apex", "Apex", "27502"), ("110", "Holly Springs", "Holly Springs", "27540"),
    ("111", "Fuquay-Varina", "Fuquay-Varina", "27526"), ("112", "Pittsboro", "Pittsboro", "27312"),
    ("113", "Wake Forest", "Wake Forest", "27587"), ("114", "Wake Forest Heritage", "Wake Forest", "27587"),
    ("115", "Garner", "Garner", "27529"), ("116", "Clayton", "Clayton", "27520"),
    ("117", "Chapel Hill Franklin", "Chapel Hill", "27514"), ("118", "Chapel Hill South", "Chapel Hill", "27517"),
]
GEO_WEIGHT = {"Urban": 0.25, "Suburban": 0.45, "Exurban": 0.13, "Small City": 0.12, "Rural": 0.05}
INCOME_MEDIAN = {"Urban": (70_000, 0.80), "Suburban": (100_000, 0.55), "Exurban": (85_000, 0.50),
                 "Small City": (75_000, 0.70), "Rural": (62_000, 0.50)}
CITY_VARIANTS = {
    "Fuquay-Varina": ["Fuquay Varina", "FUQUAY-VARINA", "Fuquay"], "Holly Springs": ["HOLLY SPGS", "Holly Spgs"],
    "Raleigh": ["Raliegh", "RALEIGH", "Ral"], "Chapel Hill": ["Chapel Hil", "CHAPEL HILL"],
    "Wake Forest": ["Wake Frst", "WAKE FOREST"], "Cary": ["CARY", "Cary NC"], "Durham": ["Durhm", "DURHAM"],
    "Apex": ["APEX"], "Garner": ["GARNER"], "Clayton": ["CLAYTON"], "Pittsboro": ["PITTSBORO"],
    "Moncure": ["MONCURE"], "New Hill": ["NEW HILL"], "Willow Spring": ["Willow Springs"],
}
UNMAPPED_CITY, UNMAPPED_ZIP = "Morrisville", "27560"
OFFER_CODES_OLD = {"GG": "GLD_GG", "TD": "GLD_TD"}
OFFER_CODES_NEW = {"GG": "GOLD_GAS_GROC", "TD": "GOLD_TRVL_DINE"}
CODE_RENAME_FROM = "2024Q1"

FIRST = ("James Mary Robert Patricia John Jennifer Michael Linda David Elizabeth William Barbara Richard Susan "
         "Joseph Jessica Thomas Sarah Charles Karen Christopher Lisa Daniel Nancy Matthew Betty Anthony Sandra "
         "Mark Ashley Donald Kimberly Steven Emily Andrew Donna Paul Michelle Joshua Carol Kenneth Amanda Kevin "
         "Melissa Brian Deborah George Stephanie Timothy Rebecca Ronald Laura Jason Helen Edward Cynthia Jeffrey "
         "Amy Ryan Angela Jacob Shirley Gary Anna Nicholas Brenda Eric Pamela Jonathan Emma Stephen Nicole Larry "
         "Samantha Justin Katherine Scott Christine Brandon Debra Benjamin Rachel Samuel Carolyn Gregory Janet "
         "Alexander Maria Patrick Olivia Frank Heather Raymond Diane Jack Julie Dennis Joyce Jerry Victoria Tyler "
         "Kelly Aaron Christina Jose Lauren Adam Joan Nathan Evelyn Henry Judith Zachary Megan Douglas Andrea "
         "Peter Cheryl Kyle Hannah Noah Jacqueline Ethan Martha Jeremy Gloria Walter Teresa Christian Ann Keith "
         "Sara Roger Madison Terry Frances Austin Kathryn Sean Janice Gerald Jean Carl Abigail Harold Alice "
         "Dylan Judy Arthur Sophia Lawrence Grace Jordan Denise Jesse Amber Bryan Doris Billy Marilyn Bruce "
         "Danielle Gabriel Beverly Joe Isabella Logan Theresa Alan Diana Juan Natalie Wayne Brittany Elijah "
         "Charlotte Randy Marie Roy Kayla Vincent Alexis Ralph Lori Eugene Wei Priya Aisha Mateo Luis Mei Omar "
         "Fatima Hiro Ananya Carlos Sofia Andre Imani").split()
LAST = ("Smith Johnson Williams Brown Jones Garcia Miller Davis Rodriguez Martinez Hernandez Lopez Gonzalez "
        "Wilson Anderson Thomas Taylor Moore Jackson Martin Lee Perez Thompson White Harris Sanchez Clark "
        "Ramirez Lewis Robinson Walker Young Allen King Wright Scott Torres Nguyen Hill Flores Green Adams "
        "Nelson Baker Hall Rivera Campbell Mitchell Carter Roberts Gomez Phillips Evans Turner Diaz Parker "
        "Cruz Edwards Collins Reyes Stewart Morris Morales Murphy Cook Rogers Gutierrez Ortiz Morgan Cooper "
        "Peterson Bailey Reed Kelly Howard Ramos Kim Cox Ward Richardson Watson Brooks Chavez Wood James "
        "Bennett Gray Mendoza Ruiz Hughes Price Alvarez Castillo Sanders Patel Myers Long Ross Foster Jimenez "
        "Powell Jenkins Perry Russell Sullivan Bell Coleman Butler Henderson Barnes Gonzales Fisher Vasquez "
        "Simmons Romero Jordan Patterson Alexander Hamilton Graham Reynolds Griffin Wallace Moreno West Cole "
        "Hayes Bryant Herrera Gibson Ellis Tran Medina Aguilar Stevens Murray Ford Castro Marshall Owens "
        "Harrison Fernandez McDonald Woods Washington Kennedy Wells Vargas Henry Chen Freeman Webb Tucker "
        "Guzman Burns Crawford Olson Simpson Porter Hunter Gordon Mendez Silva Shaw Snyder Mason Dixon Munoz "
        "Hunt Hicks Holmes Palmer Wagner Black Robertson Boyd Rose Stone Salazar Fox Warren Mills Meyer Rice "
        "Schmidt Garza Daniels Ferguson Nichols Stephens Soto Weaver Ryan Gardner Payne Grant Dunn Kelley "
        "Spencer Hawkins Arnold Pierce Vazquez Hansen Peters Santos Hart Bradley Knight Elliott Cunningham "
        "Duncan Armstrong Hudson Carroll Lane Riley Andrews Alvarado Ray Delgado Berry Perkins Hoffman").split()
STREETS = ("Oak Hollow,Pine Ridge,Maple Glen,Cedar Bluff,Willow Bend,Birch Run,Laurel Springs,Holly Grove,"
           "Magnolia Crest,Dogwood Trail,Sycamore Point,Hickory Knoll,Chestnut Hill,Elm Crossing,Aspen Creek,"
           "Juniper Way,Poplar Ridge,Redbud Lane,Sweetgum Path,Longleaf Pass,Tobacco Barn,Cotton Mill,Old Farm,"
           "Mill Pond,Stone Bridge,Quail Run,Fox Chase,Heron Cove,Bluebird Field,Cardinal Rise,Meadow View,"
           "Brookstone,Fieldcrest,Harvest Moon,Sunset Ridge,Rolling Hills,Lakeshore,Creekside,Riverbend,Ashford").split(",")
SUFFIX = ["Dr", "Ln", "Ct", "Rd", "Way", "St", "Pl", "Cir", "Trl", "Ave"]
DOMAINS = ["example.com", "example.net", "example.org", "mail.example.com", "inbox.example.net"]

# --------------------------------------------------------------------------------------
# Population (persons). Attributes are "as of 2026Q3"; income and credit vary by quarter.
# --------------------------------------------------------------------------------------
zip_codes = np.array([z[0] for z in ZIPS])
zip_city = {z[0]: z[1] for z in ZIPS}
zip_geo = {z[0]: z[2] for z in ZIPS}
zip_branch = {z[0]: z[4] for z in ZIPS}
geo_n = pd.Series([z[2] for z in ZIPS]).value_counts().to_dict()
zip_w = np.array([GEO_WEIGHT[z[2]] / geo_n[z[2]] for z in ZIPS]) * rng.uniform(0.6, 1.4, len(ZIPS))
zip_w /= zip_w.sum()

p_zip = rng.choice(zip_codes, N, p=zip_w)
p_geo = np.array([zip_geo[z] for z in p_zip])
p_branch = np.array([zip_branch[z] for z in p_zip])
p_branch[(p_branch == "113") & (rng.random(N) < 0.45)] = "114"

age_bins = [(18.5, 30), (30, 45), (45, 60), (60, 75), (75, 90)]
age_bin = rng.choice(5, N, p=[0.16, 0.28, 0.27, 0.21, 0.08])
age_2026 = np.array([rng.uniform(*age_bins[b]) for b in age_bin])
dob_i = (LAST_DAY - age_2026 * 365.25).astype(int)

med = np.array([INCOME_MEDIAN[g][0] for g in p_geo])
sig = np.array([INCOME_MEDIAN[g][1] for g in p_geo])
age_f = np.interp(age_2026, [18, 30, 45, 55, 65, 80, 90], [0.55, 0.85, 1.1, 1.15, 0.95, 0.7, 0.6])
income_2026 = np.clip(med * age_f * np.exp(rng.normal(0, 1, N) * sig), 15_000, 2_500_000)
credit_base = np.clip(rng.normal(700 + 35 * (np.log(income_2026) - np.log(85_000)) + 0.8 * (age_2026 - 45), 55, N), 480, 850)

since_i = np.empty(N, dtype=int)
since_i[:N_INITIAL] = rng.integers(d2i(date(1996, 1, 1)), QEND_I[0] + 1, N_INITIAL)
new_q = rng.integers(1, NQ, N_NEW)
since_i[N_INITIAL:] = QSTART_I[new_q] + (rng.random(N_NEW) * (QEND_I[new_q] - QSTART_I[new_q])).astype(int)
adult_i = dob_i + int(18 * 365.25) + 30
since_i = np.minimum(np.maximum(since_i, adult_i), LAST_DAY - 1)
since_q = np.searchsorted(QEND_I, since_i)  # first quarter in which the person is a customer

party_id = 100_000_001 + rng.permutation(900_000)[:N]
first = rng.choice(FIRST, N)
last = rng.choice(LAST, N)
email = np.char.lower(np.char.add(np.char.add(np.char.add(first.astype(str), "."), last.astype(str)),
                                  rng.integers(1, 999, N).astype(str)))
email = np.char.add(np.char.add(email, "@"), rng.choice(DOMAINS, N))
addr = np.char.add(np.char.add(rng.integers(100, 9999, N).astype(str), " "),
                   np.char.add(np.char.add(rng.choice(STREETS, N), " "), rng.choice(SUFFIX, N)))
opt_out = hash_u(party_id, "optout") < 0.06
digital_user = rng.random(N) < np.array([0.90, 0.85, 0.70, 0.45, 0.20])[age_bin]
mobile_user = digital_user & (rng.random(N) < np.array([0.95, 0.9, 0.75, 0.5, 0.3])[age_bin])
estatement = digital_user & (rng.random(N) < 0.6)
login_lambda = np.array([28, 24, 18, 12, 7])[age_bin] * rng.uniform(0.5, 1.5, N)

# Hidden strain sensitivity (never written to any file)
z = np.exp(rng.normal(0, 0.6, N))
z /= z.mean()

# Per-quarter income and credit
years_to_end = (NQ - 1 - np.arange(NQ)) / 4
income_q = income_2026[:, None] / (1 + WAGE_GROWTH) ** years_to_end[None, :]
credit_q = np.clip(np.rint(credit_base[:, None] + rng.normal(0, 8, (N, NQ))), 300, 850).astype(int)


def band_of(inc):
    return np.select([inc < 50_000, inc < 100_000, inc < 200_000], ["LT50K", "50K_100K", "100K_200K"], "200K_PLUS")


def tier_of(cs):
    return np.select([cs >= 740, cs >= 680, cs >= 620], ["SP", "PR", "NP"], "SUB")


band_strain = {"LT50K": 1.2, "50K_100K": 1.0, "100K_200K": 0.8, "200K_PLUS": 0.3}

# Messiness and planted person-level findings (hash-based: stable)
u_var = hash_u(party_id, "city_variant")
city_variant = u_var < CITY_VARIANT_RATE
unmapped_idx = lowest_n(party_id, "unmapped_city", N_UNMAPPED_CITY + int(city_variant.sum()))
unmapped_idx = [i for i in unmapped_idx if not city_variant[i]][:N_UNMAPPED_CITY]
unmapped = np.zeros(N, bool)
unmapped[unmapped_idx] = True
file_city = np.array([zip_city[zp] for zp in p_zip], dtype=object)
for i in np.where(city_variant)[0]:
    opts = CITY_VARIANTS.get(file_city[i], [file_city[i].upper()])
    file_city[i] = opts[int(hash_u([party_id[i]], "variant_pick")[0] * len(opts))]
file_zip = p_zip.astype(object).copy()
file_city[unmapped] = UNMAPPED_CITY
file_zip[unmapped] = UNMAPPED_ZIP
plus4 = hash_u(party_id, "zip4") < 0.08
for i in np.where(plus4)[0]:
    file_zip[i] = f"{file_zip[i]}-{int(hash_u([party_id[i]], 'p4')[0] * 9000) + 1000}"
trail = hash_u(party_id, "trail") < 0.05
email_mixed = hash_u(party_id, "emailcase") < 0.10
file_email = email.astype(object)
for i in np.where(email_mixed)[0]:
    file_email[i] = file_email[i].title()

# a: duplicate parties (same person, new PARTY_ID)
dup = hash_u(party_id, "dup_party") < DUP_RATE
dup_idx = np.where(dup)[0]
dup_party_id = 101_000_001 + rng.permutation(900_000)[: len(dup_idx)]
dup_q = np.array([rng.integers(since_q[i], NQ) for i in dup_idx])
dup_since_i = np.maximum(QSTART_I[dup_q] + rng.integers(0, 80, len(dup_idx)), since_i[dup_idx])

# --------------------------------------------------------------------------------------
# Deposit accounts
# --------------------------------------------------------------------------------------
owners, prods = [], []
has_chk = rng.random(N) < 0.92
chk_prem = rng.random(N) < np.where(income_2026 > 150_000, 0.5, 0.1)
for i in np.where(has_chk)[0]:
    owners.append(i); prods.append("DDA_PREM" if chk_prem[i] else "DDA_STD")
for i in np.where(rng.random(N) < 0.08)[0]:
    owners.append(i); prods.append("DDA_STD")
for i in np.where(rng.random(N) < 0.45)[0]:
    owners.append(i); prods.append("SAV_REG")
for i in np.where(rng.random(N) < np.where(income_2026 > 100_000, 0.25, 0.06))[0]:
    owners.append(i); prods.append("MMDA")
owners = np.array(owners)
prods = np.array(prods)
order = np.lexsort((prods, owners))
owners, prods = owners[order], prods[order]
NA = len(owners)
acct_nbr = (4_000_000_000 + rng.permutation(10_000_000)[:NA]).astype(np.int64)
open_i = np.minimum(since_i[owners] + rng.integers(0, 1096, NA), LAST_DAY - 5)
close_flag = hash_u(acct_nbr, "close") < 0.03
lo = np.maximum(open_i, d2i(date(2021, 1, 1))) + 90
close_i = np.where(close_flag & (lo < LAST_DAY), lo + (rng.random(NA) * np.maximum(LAST_DAY - lo, 1)).astype(int), -1)
cif = party_id[owners].astype(np.int64)
# a: half of the duplicate persons opened a later account under the duplicate party
dup_map = dict(zip(dup_idx, dup_party_id))
first_acct = np.r_[True, owners[1:] != owners[:-1]]
dup_acct_mask = np.zeros(NA, bool)
reassign_coin = hash_u(party_id[dup_idx], "dup_has_acct") < 0.5
reassign_persons = set(dup_idx[reassign_coin])
for k in range(NA):
    o = owners[k]
    if o in reassign_persons and not first_acct[k]:
        cif[k] = dup_map[o]
        dup_acct_mask[k] = True
# b: orphan accounts (CIF matches no party)
orph_cif = 109_000_001 + rng.permutation(900_000)[:N_ORPHAN_ACCTS]
orph_acct = (4_000_000_000 + 10_000_000 + rng.permutation(1_000_000)[:N_ORPHAN_ACCTS]).astype(np.int64)
orph_open = rng.integers(d2i(date(2015, 1, 1)), QEND_I[-3], N_ORPHAN_ACCTS)
orph_prod = rng.choice(["DDA_STD", "SAV_REG"], N_ORPHAN_ACCTS, p=[0.7, 0.3])

all_acct = np.r_[acct_nbr, orph_acct]
all_cif = np.r_[cif, orph_cif]
all_prod = np.r_[prods, orph_prod]
all_open = np.r_[open_i, orph_open]
all_close = np.r_[close_i, -np.ones(N_ORPHAN_ACCTS, int)]
all_owner = np.r_[owners, -np.ones(N_ORPHAN_ACCTS, int)]
all_branch = np.r_[p_branch[owners], rng.choice([b[0] for b in BRANCHES], N_ORPHAN_ACCTS)]
NALL = len(all_acct)
own_inc = np.where(all_owner >= 0, income_2026[np.maximum(all_owner, 0)], 70_000.0)
chk_base = own_inc / 12 * np.exp(rng.normal(0, 0.5, NALL))
sav_base = own_inc * rng.uniform(0.03, 0.5, NALL)
mmda_base = own_inc * rng.uniform(0.2, 1.0, NALL)
cr_share = rng.uniform(0.7, 0.95, NALL)

# --------------------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------------------
summary = {"seed": SEED, "files": 0, "rows": {}}


def period_dir(system, label):
    base = HOLD if label in HOLDBACK_PERIODS else LANDING
    other = LANDING if base == HOLD else HOLD
    stale = f"{other}/{system}/{label}"
    if os.path.isdir(stale):
        shutil.rmtree(stale)
    d = f"{base}/{system}/{label}"
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)
    return d


def write_csv(df, path, sep=","):
    df.to_csv(path, index=False, sep=sep, quoting=csv.QUOTE_MINIMAL)
    summary["files"] += 1
    key = path.split("/")[-3] if "/" in path else path
    summary["rows"][key] = summary["rows"].get(key, 0) + len(df)


def write_manifest(d, system, label, files, delivered):
    m = {"source_system": system, "period": label, "delivered_ts": f"{delivered}T06:00:00Z", "files": files}
    with open(f"{d}/MANIFEST_{system}_{label}.json", "w") as fh:  # no leading "_": Spark skips such files
        json.dump(m, fh, indent=2)
    summary["files"] += 1


def fmt_ts(day_i, secs):
    return [f"{d} {int(s)//3600:02d}:{(int(s)%3600)//60:02d}:{int(s)%60:02d}" for d, s in zip(i2s(day_i), secs)]


ak = {"generated_by": "src/data/generate.py", "seed": SEED, "holdback_periods": sorted(HOLDBACK_PERIODS)}

# Reference files and public CPI
os.makedirs(f"{LANDING}/ref", exist_ok=True)
pd.DataFrame(ZIPS, columns=["POSTAL_CD", "CITY_NM", "GEO_TYPE", "BANKING_REGION", "HOME_BR_NBR"]).to_csv(
    f"{LANDING}/ref/branch_zip_region.csv", index=False)
pd.DataFrame(BRANCHES, columns=["BR_NBR", "BRANCH_NM", "CITY_NM", "POSTAL_CD"]).to_csv(
    f"{LANDING}/ref/branches.csv", index=False)
pd.DataFrame([
    {"offer_cd": "GLD_GG", "offer_variant": "GAS_GROCERIES", "offer_name": "Gold 3% Cashback Gas and Groceries", "valid_from": "2022-01-01", "valid_to": "2023-12-31"},
    {"offer_cd": "GLD_TD", "offer_variant": "TRAVEL_DINING", "offer_name": "Gold 5x Points Travel and Dining", "valid_from": "2022-01-01", "valid_to": "2023-12-31"},
    {"offer_cd": "GOLD_GAS_GROC", "offer_variant": "GAS_GROCERIES", "offer_name": "Gold 3% Cashback Gas and Groceries", "valid_from": "2024-01-01", "valid_to": ""},
    {"offer_cd": "GOLD_TRVL_DINE", "offer_variant": "TRAVEL_DINING", "offer_name": "Gold 5x Points Travel and Dining", "valid_from": "2024-01-01", "valid_to": ""},
]).to_csv(f"{LANDING}/ref/offer_code_map.csv", index=False)
os.makedirs(f"{LANDING}/cpi_food", exist_ok=True)
shutil.copy(args.cpi_path, f"{LANDING}/cpi_food/CUUR0300SAF11.csv")
summary["files"] += 5

# --------------------------------------------------------------------------------------
# ECIF party deltas (pipe-delimited)
# --------------------------------------------------------------------------------------
ecif_missing_income = ecif_missing_credit = 0
ecif_rows_total = 0
dup_rows_written = 0
for qi, label in enumerate(QLABEL):
    rq = np.random.default_rng([SEED, 1, qi])
    if qi == 0:
        idx = np.where(since_q == 0)[0]
    else:
        new = np.where(since_q == qi)[0]
        existing = np.where(since_q < qi)[0]
        changed = rq.choice(existing, min(5_000, len(existing)), replace=False) if len(existing) else np.array([], int)
        idx = np.r_[new, changed]
    dsel = dup_idx[dup_q == qi]
    dsel_ids = np.array([dup_map[i] for i in dsel], dtype=np.int64)
    rows_idx = np.r_[idx, dsel]
    pid = np.r_[party_id[idx], dsel_ids]
    is_dup = np.r_[np.zeros(len(idx), bool), np.ones(len(dsel), bool)]
    fn = first[rows_idx].astype(object)
    ln = last[rows_idx].astype(object)
    tr = trail[rows_idx]
    fn = np.where(tr, fn + "  ", fn)
    city = np.where(tr, file_city[rows_idx] + " ", file_city[rows_idx])
    em = file_email[rows_idx].copy()
    em = np.where(is_dup, np.char.upper(em.astype(str)).astype(object), em)
    em = np.where(is_dup & (np.arange(len(em)) % 2 == 0), " " + em + " ", em)
    inc = np.round(income_q[rows_idx, qi], -3)
    cs = credit_q[rows_idx, qi].astype(object)
    inc_s = np.array([f"{v:.2f}" for v in inc], dtype=object)
    miss_inc = rq.random(len(rows_idx)) < 0.04
    miss_cs = rq.random(len(rows_idx)) < 0.015
    inc_s[miss_inc] = ""
    cs[miss_cs] = ""
    ecif_missing_income += int(miss_inc.sum())
    ecif_missing_credit += int(miss_cs.sum())
    cust_since = np.r_[since_i[idx], dup_since_i[np.searchsorted(dup_idx, dsel)]] if len(dsel) else since_i[idx]
    upd_day = np.minimum(QEND_I[qi], np.maximum(QSTART_I[qi], QEND_I[qi] - rq.integers(0, 85, len(rows_idx))))
    df = pd.DataFrame({
        "PARTY_ID": pid, "PARTY_TYPE_CD": "IND", "FIRST_NM": fn, "LAST_NM": ln,
        "BIRTH_DT": i2s(dob_i[rows_idx]), "EMAIL_ADDR": em, "ADDR_LINE_1": addr[rows_idx],
        "CITY_NM": city, "STATE_CD": "NC", "POSTAL_CD": file_zip[rows_idx],
        "HH_INCOME_AMT": inc_s, "CREDIT_SCORE": cs, "MKTG_OPT_OUT_IND": np.where(opt_out[rows_idx], "Y", "N"),
        "CUST_SINCE_DT": i2s(cust_since), "HOME_BR_NBR": p_branch[rows_idx],
        "REC_UPDT_TS": fmt_ts(upd_day, rq.integers(0, 86_400, len(rows_idx))), "SRC_SYS_CD": "ECIF",
    })
    d = period_dir("ecif", label)
    fname = f"ECIF_PARTY_DELTA_{QEND[qi].strftime('%Y%m%d')}.csv"
    write_csv(df, f"{d}/{fname}", sep="|")
    write_manifest(d, "ECIF", label, [{"file": fname, "record_count": len(df)}], (QEND[qi] + timedelta(days=4)).isoformat())
    ecif_rows_total += len(df)
    dup_rows_written += int(is_dup.sum())

ak["ecif"] = {"rows_total": ecif_rows_total, "persons": int(N), "missing_income_rows": ecif_missing_income,
              "missing_credit_rows": ecif_missing_credit}

# --------------------------------------------------------------------------------------
# Core deposit: account deltas and quarter-end balance snapshots
# --------------------------------------------------------------------------------------
bal_rows_total, bal_short_ids = 0, []
for qi, label in enumerate(QLABEL):
    rq = np.random.default_rng([SEED, 2, qi])
    qe = QEND_I[qi]
    if qi == 0:
        amask = (all_open <= qe) & ((all_close == -1) | (all_close > qe))
    else:
        pe = QEND_I[qi - 1]
        amask = ((all_open > pe) & (all_open <= qe)) | ((all_close > pe) & (all_close <= qe))
    acc = pd.DataFrame({
        "ACCT_NBR": all_acct[amask], "CIF_NBR": [str(c).zfill(12) for c in all_cif[amask]],
        "PROD_CD": all_prod[amask], "OPEN_DT": i2s(all_open[amask]),
        "CLOSE_DT": [("" if c == -1 or c > qe else s) for c, s in zip(all_close[amask], i2s(np.maximum(all_close[amask], 0)))],
        "BR_NBR": all_branch[amask],
        "ACCT_STAT_CD": np.where((all_close[amask] != -1) & (all_close[amask] <= qe), "C", "A"),
    })
    omask = (all_open <= qe) & ((all_close == -1) | (all_close > qe))
    ix = np.where(omask)[0]
    own = all_owner[ix]
    has_own = own >= 0
    o = np.maximum(own, 0)
    inc_qtr = np.where(has_own, income_q[o, qi], 70_000.0) / 4
    bands = band_of(np.where(has_own, income_q[o, qi], 70_000.0))
    s = np.where(has_own, z[o] * CN[qi] * np.vectorize(band_strain.get)(bands), 0.0)
    prod = all_prod[ix]
    is_chk = np.char.startswith(prod.astype(str), "DDA")
    is_mmda = prod == "MMDA"
    cr = np.where(is_chk, inc_qtr * cr_share[ix] * rq.uniform(0.92, 1.08, len(ix)),
                  inc_qtr * 0.02 * rq.uniform(0.5, 1.5, len(ix)))
    net = np.where(is_chk, inc_qtr * (0.02 - 0.18 * s + rq.normal(0, 0.04, len(ix))),
                   cr - np.where(is_mmda, mmda_base[ix], sav_base[ix]) * 0.25 * s * rq.uniform(0.5, 1.5, len(ix)))
    dr = cr - net
    ledger = np.where(is_chk, np.maximum(50, chk_base[ix] * (1 - 0.6 * np.minimum(s, 1)) * np.exp(rq.normal(0, 0.15, len(ix)))),
                      np.where(is_mmda, mmda_base[ix], sav_base[ix]) * np.exp(-1.2 * s) * np.exp(rq.normal(0, 0.1, len(ix))))
    nsf = np.where(is_chk, rq.poisson(0.05 + 1.0 * s), 0)
    bal = pd.DataFrame({
        "ACCT_NBR": all_acct[ix], "SNAP_DT": i2s(np.full(len(ix), qe)), "LEDGER_BAL": np.round(ledger, 2),
        "AVG_BAL_QTD": np.round(ledger * rq.uniform(0.9, 1.1, len(ix)), 2), "TOT_CR_AMT_QTD": np.round(cr, 2),
        "TOT_DR_AMT_QTD": np.round(dr, 2), "NSF_CNT_QTD": nsf,
    })
    full_count, full_total = len(bal), round(float(bal["LEDGER_BAL"].sum()), 2)
    if label == "2025Q2":  # g: file is short of its manifest
        drop = lowest_n(bal["ACCT_NBR"].values, "bal_short", N_BAL_SHORT)
        bal_short_ids = bal["ACCT_NBR"].values[drop].tolist()
        bal = bal.drop(bal.index[drop])
    d = period_dir("core_deposit", label)
    stamp = QEND[qi].strftime("%Y%m%d")
    write_csv(acc, f"{d}/DEP_ACCT_{stamp}.csv")
    write_csv(bal, f"{d}/DEP_BAL_SNAP_{stamp}.csv")
    write_manifest(d, "CORE_DEPOSIT", label, [
        {"file": f"DEP_ACCT_{stamp}.csv", "record_count": len(acc)},
        {"file": f"DEP_BAL_SNAP_{stamp}.csv", "record_count": full_count, "control_total_LEDGER_BAL": full_total},
    ], (QEND[qi] + timedelta(days=5)).isoformat())
    bal_rows_total += len(bal)

ak["core_deposit"] = {"accounts": int(NALL), "balance_rows_total": bal_rows_total}

# --------------------------------------------------------------------------------------
# Digital channel (JSON lines, quarterly rows)
# --------------------------------------------------------------------------------------
late_rows = None
dig_rows_total = 0
q25q4, q26q1 = QLABEL.index("2025Q4"), QLABEL.index("2026Q1")
for qi, label in enumerate(QLABEL):
    rq = np.random.default_rng([SEED, 3, qi])
    ix = np.where(digital_user & (since_q <= qi))[0]
    df = pd.DataFrame({
        "customerRef": party_id[ix].astype(str), "periodEnd": i2s(np.full(len(ix), QEND_I[qi])),
        "loginCount": rq.poisson(login_lambda[ix] * 3), "mobileActive": mobile_user[ix],
        "billPayCount": rq.poisson(1.5, len(ix)), "eStatement": estatement[ix],
    })
    if qi == q25q4:  # late records: these 2025Q4 rows arrive in the 2026Q1 file
        late = lowest_n(df["customerRef"].values, "late_digital", N_LATE_DIGITAL)
        late_rows = df.iloc[late].copy()
        df = df.drop(df.index[late])
    if qi == q26q1 and late_rows is not None:
        df = pd.concat([df, late_rows], ignore_index=True)
    d = period_dir("digital", label)
    fname = f"digital_activity_{QEND[qi].strftime('%Y%m%d')}.jsonl"
    df.to_json(f"{d}/{fname}", orient="records", lines=True)
    summary["files"] += 1
    write_manifest(d, "DIGITAL", label, [{"file": fname, "record_count": len(df)}], (QEND[qi] + timedelta(days=3)).isoformat())
    dig_rows_total += len(df)

ak["digital"] = {"rows_total": dig_rows_total}

# --------------------------------------------------------------------------------------
# Campaigns: vendor-style selection, offers and responses
# --------------------------------------------------------------------------------------
accepted_before = np.zeros(N, bool)
spikes_out = []
spike_cells_used = {}
offers_all, resp_all = [], []
card_seq = 0
for ci, qi in enumerate(CAMPAIGN_IDX):
    rq = np.random.default_rng([SEED, 4, qi])
    y, q = QUARTERS[qi]
    camp = f"GLD-{QLABEL[qi]}"
    elig = (since_q < qi) & (credit_q[:, qi - 1] >= 660) & ~opt_out & ~accepted_before
    band = band_of(income_q[:, qi - 1])
    tier = tier_of(credit_q[:, qi - 1])
    cohort = np.isin(p_geo, ["Suburban", "Exurban"]) & np.isin(band, ["50K_100K", "100K_200K"]) & np.isin(tier, ["PR", "SP"]) & ~unmapped
    niche = (p_geo == "Urban") & (band == "200K_PLUS") & (tier == "SP") & ~unmapped
    pool_c = np.where(elig & cohort)[0]
    pool_n = np.where(elig & niche)[0]
    pool_r = np.where(elig & ~cohort & ~niche)[0]
    sel_c = rq.choice(pool_c, min(N_COHORT_OFFERS, len(pool_c)), replace=False)
    sel_n = rq.choice(pool_n, min(N_NICHE_OFFERS, len(pool_n)), replace=False)
    w = np.vectorize({"LT50K": 0.4, "50K_100K": 1.0, "100K_200K": 1.5, "200K_PLUS": 2.0}.get)(band[pool_r])
    sel_r = rq.choice(pool_r, OFFERS_PER_CAMPAIGN - len(sel_c) - len(sel_n), replace=False, p=w / w.sum())
    sel = np.r_[sel_c, sel_n, sel_r]
    grp = np.r_[np.full(len(sel_c), "C"), np.full(len(sel_n), "N"), np.full(len(sel_r), "R")]
    td_p = np.where(grp == "C", 0.5, np.where(grp == "N", 0.85, np.where(np.isin(band[sel], ["100K_200K", "200K_PLUS"]), 0.6, 0.4)))
    variant = np.where(rq.random(len(sel)) < td_p, "TD", "GG")
    c_pos = np.where(grp == "C")[0]
    variant[c_pos] = "TD"
    variant[c_pos[rq.permutation(len(c_pos))[:N_COHORT_GG]]] = "GG"  # exactly N_COHORT_GG per campaign
    codes = OFFER_CODES_NEW if QLABEL[qi] >= CODE_RENAME_FROM else OFFER_CODES_OLD
    season = SEASON[q]
    tierf = np.vectorize({"SP": 1.1, "PR": 1.0, "NP": 0.7, "SUB": 0.5}.get)(tier[sel])
    s_i = z[sel] * CN[qi] * np.vectorize(band_strain.get)(band[sel])
    p = np.where(variant == "GG",
                 np.where(grp == "C", (ALPHA + BETA * CN[qi]) * season * z[sel], 0.022 * season * tierf * (1 + 0.25 * s_i)),
                 np.where(grp == "N", 0.07 * season, 0.019 * season * tierf))
    p = np.clip(p, 0, 0.9)
    u = rq.random(len(sel))
    acc = u < p
    # F3: the cohort's Gas and Groceries accept COUNT follows the planted path exactly on the
    # anchor campaigns (small noise elsewhere); WHO accepts is a weighted draw on strain
    # sensitivity, so deposit-visible strain still predicts acceptance.
    cg = np.where((grp == "C") & (variant == "GG"))[0]
    eps = 0.0 if QLABEL[qi] in ANCHORS else rq.normal(0, PATH_NOISE_SD)
    target = (ALPHA + BETA * CN[qi]) * season * (1 + eps)
    k = int(round(target * len(cg)))
    keys = -np.log(np.maximum(u[cg], 1e-12)) / z[sel[cg]]
    acc[cg] = False
    acc[cg[np.argsort(keys, kind="stable")[:k]]] = True
    spike_flag = np.zeros(len(sel), bool)
    for (lbl, g, v, rate) in SPIKES:
        if lbl != QLABEL[qi]:
            continue
        m = (grp == "R") & (p_geo[sel] == g) & (variant == v) & ~unmapped[sel]
        cells = pd.Series(np.arange(len(sel))[m]).groupby([band[sel][m], tier[sel][m]]).apply(list)
        # a cell may spike at most twice, at least 2 years apart (keeps spikes one-off)
        yr = int(lbl[:4])
        cands = [kv for kv in cells.items() if len(kv[1]) >= SPIKE_MIN_OFFERS
                 and all(yr - u_yr >= 2 for u_yr in spike_cells_used.get((g, v) + kv[0], []))
                 and len(spike_cells_used.get((g, v) + kv[0], [])) < 2]
        assert cands, (lbl, g, v)
        (cb, ct), members = max(cands, key=lambda kv: (len(kv[1]), kv[0]))
        spike_cells_used.setdefault((g, v, cb, ct), []).append(yr)
        assert len(members) >= SPIKE_MIN_OFFERS, (lbl, g, v, len(members))
        members = np.array(members)
        k_s = int(round(rate * len(members)))
        acc[members] = False
        acc[members[np.argsort(u[members], kind="stable")[:k_s]]] = True
        spike_flag[members] = True
        spikes_out.append({"campaign": lbl, "geo_type": g, "income_band": cb, "credit_tier": ct,
                           "offer": "GAS_GROCERIES" if v == "GG" else "TRAVEL_DINING",
                           "offers": int(len(members)), "accepts": k_s, "rate": round(k_s / len(members), 4)})
    anap = ~acc & (u < p * (1 + np.where(tier[sel] == "NP", 0.6, 0.15)))
    chan = np.where(digital_user[sel], rq.choice(["MAIL", "EMAIL", "MOBILE"], len(sel), p=[0.45, 0.35, 0.20]), "MAIL")
    chan = np.where((chan == "MOBILE") & ~mobile_user[sel], "EMAIL", chan)
    drop_i = QSTART_I[qi] + rq.integers(0, 14, len(sel))
    oid = np.array([f"OF-{y % 100:02d}Q{q}-{k:06d}" for k in range(1, len(sel) + 1)])
    offers_all.append(pd.DataFrame({
        "offer_id": oid, "campaign_cd": camp, "cust_ref": party_id[sel], "offer_cd": [codes[v] for v in variant],
        "channel_cd": chan, "drop_dt": i2s(drop_i), "credit_tier_at_select": tier[sel], "income_band_at_select": band[sel],
        "_qi": qi, "_person": sel, "_variant": variant, "_grp": grp, "_drop_i": drop_i, "_spike": spike_flag,
    }))
    rmask = acc | anap
    rdays = np.clip((rq.gamma(2.0, 12.0, len(sel)) + 3).astype(int), 3, 88)
    n_acc = int(acc.sum())
    cards = [f"GC{card_seq + k:010d}" for k in range(1, n_acc + 1)]
    card_seq += n_acc
    card_col = np.full(len(sel), "", dtype=object)
    card_col[acc] = cards
    resp_all.append(pd.DataFrame({
        "offer_id": oid[rmask], "resp_dt_i": (drop_i + rdays)[rmask],
        "resp_status_cd": np.where(acc, "ACCEPTED", "APPLIED_NOT_APPROVED")[rmask], "card_acct_ref": card_col[rmask],
        "_qi": qi,
    }))
    accepted_before[sel[acc]] = True

offers = pd.concat(offers_all, ignore_index=True)
resp = pd.concat(resp_all, ignore_index=True)

# d: unknown offer code on exactly N_UNKNOWN_CODE offers
# planted d and e never touch the cohort's Gas and Groceries offers, so F3 stays exact
protect = set(offers.loc[((offers["_grp"] == "C") & (offers["_variant"] == "GG")) | offers["_spike"], "offer_id"])
cand = offers.index[~offers["offer_id"].isin(protect)]
unk = cand[lowest_n(offers.loc[cand, "offer_id"].values, "unknown_code", N_UNKNOWN_CODE)]
unk = offers.index.get_indexer(unk)
offers.loc[offers.index[unk], "offer_cd"] = "GLD_XX"
unknown_code_ids = set(offers["offer_id"].values[unk])
# e: responses dated before the drop date
drop_lookup = offers.set_index("offer_id")["_drop_i"]
rcand = np.where(~resp["offer_id"].isin(protect).values)[0]
early = rcand[lowest_n(resp["offer_id"].values[rcand], "early_resp", N_EARLY_RESP)]
resp.loc[resp.index[early], "resp_dt_i"] = drop_lookup.loc[resp["offer_id"].values[early]].values - (1 + early % 10)
early_ids = set(resp["offer_id"].values[early])
# e: responses for offers that do not exist
rf = np.random.default_rng([SEED, 5])
fake_q = rf.choice(CAMPAIGN_IDX, N_FAKE_OFFER_RESP)
fake = pd.DataFrame({
    "offer_id": [f"OF-{QUARTERS[qq][0] % 100:02d}Q{QUARTERS[qq][1]}-{900000 + k:06d}" for k, qq in enumerate(fake_q)],
    "resp_dt_i": QSTART_I[fake_q] + rf.integers(10, 80, N_FAKE_OFFER_RESP),
    "resp_status_cd": rf.choice(["ACCEPTED", "APPLIED_NOT_APPROVED"], N_FAKE_OFFER_RESP, p=[0.7, 0.3]),
    "card_acct_ref": "", "_qi": fake_q,
})
resp = pd.concat([resp, fake], ignore_index=True).sort_values(["_qi", "resp_dt_i", "offer_id"], kind="stable").reset_index(drop=True)
resp["resp_id"] = [f"R{QLABEL[qq].replace('Q', '')}{k:07d}" for k, qq in zip(resp.groupby("_qi").cumcount() + 1, resp["_qi"])]

resend_rows = 0
for qi in CAMPAIGN_IDX:
    label = QLABEL[qi]
    camp = f"GLD-{label}"
    o = offers[offers["_qi"] == qi]
    r = resp[resp["_qi"] == qi]
    d = period_dir("campaign_offer", label)
    of = f"GOLD_OFFER_DROP_{camp}.csv"
    write_csv(o[["offer_id", "campaign_cd", "cust_ref", "offer_cd", "channel_cd", "drop_dt",
                 "credit_tier_at_select", "income_band_at_select"]], f"{d}/{of}")
    write_manifest(d, "CAMPAIGN_TOOL", label, [{"file": of, "record_count": len(o)}], (QSTART[qi] + timedelta(days=15)).isoformat())
    deliv = QEND[qi] + timedelta(days=95)
    rd = r.assign(resp_dt=i2s(r["resp_dt_i"].values))[["resp_id", "offer_id", "resp_dt", "resp_status_cd", "card_acct_ref"]]
    d = period_dir("campaign_response", label)
    rfile = f"GOLD_OFFER_RESP_{camp}_{deliv.strftime('%Y%m%d')}.csv"
    write_csv(rd, f"{d}/{rfile}")
    files = [{"file": rfile, "record_count": len(rd)}]
    if label == "2024Q2":  # c: the same response file is sent again
        rs = f"GOLD_OFFER_RESP_{camp}_{(deliv + timedelta(days=6)).strftime('%Y%m%d')}_RESEND.csv"
        write_csv(rd, f"{d}/{rs}")
        files.append({"file": rs, "record_count": len(rd)})
        resend_rows = len(rd)
    write_manifest(d, "CAMPAIGN_TOOL", label, files, (deliv + timedelta(days=7)).isoformat())

# --------------------------------------------------------------------------------------
# Vendor cohort report (one dimension at a time, vendor's own labels)
# --------------------------------------------------------------------------------------
valid_resp = resp[(resp["resp_status_cd"] == "ACCEPTED") & resp["offer_id"].isin(offers["offer_id"])]
accepted_ids = set(valid_resp["offer_id"])
offers["_accepted"] = offers["offer_id"].isin(accepted_ids)
for qi in CAMPAIGN_IDX:
    label = QLABEL[qi]
    o = offers[offers["_qi"] == qi]
    per = o["_person"].values
    age = (o["_drop_i"].values - dob_i[per]) / 365.25
    inc = income_q[per, qi - 1]
    dims = {
        "Geo Type": np.select([p_geo[per] == "Urban", np.isin(p_geo[per], ["Suburban", "Exurban"])], ["Urban Core", "Suburb/Exurb"], "Small Town/Rural"),
        "Household Income": np.select([inc < 75_000, inc < 150_000], ["Under $75K", "$75K-$150K"], "$150K+"),
        "Credit Profile": np.select([o["credit_tier_at_select"].values == "SP", o["credit_tier_at_select"].values == "PR"], ["Excellent", "Good"], "Fair"),
        "Age": np.select([age < 35, age < 55], ["18-34", "35-54"], "55+"),
        "Offer": np.where(o["_variant"].values == "GG", "Gas & Grocery", "Travel & Dining"),
    }
    rows = [{"dimension": "Total", "segment": "All", "offersSent": int(len(o)), "accepts": int(o["_accepted"].sum()),
             "acceptRatePct": round(100 * o["_accepted"].mean(), 2)}]
    for dim, vals in dims.items():
        for seg in sorted(set(vals)):
            m = vals == seg
            rows.append({"dimension": dim, "segment": seg, "offersSent": int(m.sum()),
                         "accepts": int(o["_accepted"].values[m].sum()),
                         "acceptRatePct": round(100 * o["_accepted"].values[m].mean(), 2)})
    rep_date = QEND[qi] + timedelta(days=100)
    d = period_dir("vendor_report", label)
    vf = f"vendor_cohort_report_GLD-{label}.json"
    with open(f"{d}/{vf}", "w") as fh:
        json.dump({"campaign": f"GLD-{label}", "reportDate": rep_date.isoformat(), "vendorRef": "VND-CARDS-01", "rows": rows}, fh, indent=1)
    summary["files"] += 1
    write_manifest(d, "VENDOR", label, [{"file": vf, "record_count": len(rows)}], rep_date.isoformat())

# --------------------------------------------------------------------------------------
# Answer key (computed the way the pipeline should see the files)
# --------------------------------------------------------------------------------------
ref_zip_geo = {z[0]: z[2] for z in ZIPS}
geo_file = np.array([ref_zip_geo.get(str(zp)[:5]) for zp in file_zip], dtype=object)  # None for unmapped
valid_off = offers[offers["offer_cd"] != "GLD_XX"].copy()
good_resp = resp[(resp["resp_status_cd"] == "ACCEPTED") & resp["offer_id"].isin(valid_off["offer_id"])
                 & ~resp["offer_id"].isin(early_ids)]
valid_off["acc"] = valid_off["offer_id"].isin(set(good_resp["offer_id"]))
valid_off["geo"] = geo_file[valid_off["_person"].values]
valid_off["cohort"] = (valid_off["geo"].isin(["Suburban", "Exurban"]) & valid_off["income_band_at_select"].isin(["50K_100K", "100K_200K"])
                       & valid_off["credit_tier_at_select"].isin(["PR", "SP"]))
valid_off["niche"] = (valid_off["geo"] == "Urban") & (valid_off["income_band_at_select"] == "200K_PLUS") & (valid_off["credit_tier_at_select"] == "SP")
valid_off["camp"] = valid_off["campaign_cd"].str[4:]
valid_off["year"] = valid_off["camp"].str[:4]

camp_rate = valid_off.groupby("camp")["acc"].agg(["size", "sum", "mean"])
gg = valid_off[valid_off["_variant"] == "GG"]
coh_gg = gg[gg["cohort"]]
coh_year = coh_gg.groupby("year")["acc"].mean()
coh_q = coh_gg.groupby("camp")["acc"].mean()
td_niche = valid_off[(valid_off["_variant"] == "TD") & valid_off["niche"]].groupby("year")["acc"].mean()
season_rate = valid_off.assign(qtr=valid_off["camp"].str[-2:]).groupby("qtr")["acc"].mean()

ak["data_quality"] = {
    "a_duplicate_parties": int(len(dup_idx)),
    "a_duplicate_party_rows_written": int(dup_rows_written),
    "a_accounts_under_duplicate_party": int(dup_acct_mask.sum()),
    "b_orphan_accounts": int(N_ORPHAN_ACCTS),
    "c_resent_file": "campaign_response/2024Q2 *_RESEND.csv",
    "c_resent_rows": int(resend_rows),
    "d_offers_old_codes": int(offers["offer_cd"].isin(OFFER_CODES_OLD.values()).sum()),
    "d_offers_new_codes": int(offers["offer_cd"].isin(OFFER_CODES_NEW.values()).sum()),
    "d_offers_unknown_code_GLD_XX": int(len(unknown_code_ids)),
    "e_responses_unknown_offer": int(N_FAKE_OFFER_RESP),
    "e_responses_before_drop": int(N_EARLY_RESP),
    "f_persons_city_variant": int(city_variant.sum()),
    "f_persons_unmapped_city": int(unmapped.sum()),
    "g_balance_period": "2025Q2",
    "g_balance_rows_short_of_manifest": int(N_BAL_SHORT),
    "late_digital_rows_2025Q4_in_2026Q1_file": int(N_LATE_DIGITAL),
    "public_cpi_missing_month": "2025-10 published as '-'",
}
ak["business"] = {
    "offers_total_valid": int(len(valid_off)),
    "accepts_total_valid": int(valid_off["acc"].sum()),
    "overall_rate": round(float(valid_off["acc"].mean()), 4),
    "campaign_rate_min": round(float(camp_rate["mean"].min()), 4),
    "campaign_rate_max": round(float(camp_rate["mean"].max()), 4),
    "F2_rate_by_quarter_of_year": {k: round(float(v), 4) for k, v in season_rate.items()},
    "F3_cohort_gg_rate_by_year": {k: round(float(v), 4) for k, v in coh_year.items()},
    "F3_cohort_gg_rate_2022Q2": round(float(coh_q.get("2022Q2", float("nan"))), 4),
    "F3_cohort_gg_rate_2026Q2": round(float(coh_q.get("2026Q2", float("nan"))), 4),
    "F3_cohort_gg_rate_q2_by_year": {k[:4]: round(float(v), 4) for k, v in coh_q.items() if k.endswith("Q2")},
    "F4_cohort_share_of_offers": round(float(valid_off["cohort"].mean()), 4),
    "F4_cohort_share_gg_within_cohort": round(float((valid_off[valid_off["cohort"]]["_variant"] == "GG").mean()), 4),
    "F7_spikes": spikes_out,
    "F5_niche_td_rate_by_year": {k: round(float(v), 4) for k, v in td_niche.items()},
    "F6_age_in_acceptance_rule": "none (age never enters the planted rule)",
    "calibration": {"alpha": round(float(ALPHA), 5), "beta": round(float(BETA), 5), "season": SEASON,
                    "wage_growth": WAGE_GROWTH},
}
ak["cohort_definitions"] = {
    "F3_cohort": "GEO_TYPE in (Suburban, Exurban) AND income_band_at_select in (50K_100K, 100K_200K) AND credit_tier_at_select in (PR, SP)",
    "F5_niche": "GEO_TYPE = Urban AND income_band_at_select = 200K_PLUS AND credit_tier_at_select = SP",
    "valid_accept": "resp_status_cd = ACCEPTED, offer exists with a known code, resp_dt >= drop_dt, one per offer",
}
os.makedirs(f"{HOLD}/_meta", exist_ok=True)
with open(f"{HOLD}/_meta/answer_key.json", "w") as fh:
    json.dump(ak, fh, indent=2)

summary["answer_key"] = ak
print(json.dumps(summary, default=str))
