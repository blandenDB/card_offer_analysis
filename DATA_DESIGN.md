# Data Design

**Written 2026-12-09.** How the synthetic data is generated and what is planted in it. All bank data is synthetic (fixed seed `20261209`, hash-based selection, byte-identical reruns). The only real data is the public BLS series CUUR0300SAF11 (food at home, South region); see `src/data/public/SOURCE.md`. Exact planted counts are in `evidence/00_answer_key.md`.

> Disclosure: the acceptance patterns below were planted on purpose so the build has something real to find. A result from this data shows the method recovers this kind of structure; it does not show that the pattern exists at a real bank.

## 1. Sources and files
Folder per system and quarter: `/Volumes/c360_bank/card_offer_analysis/landing/<system>/<YYYYQn>/`, each with a `MANIFEST_<system>_<period>.json` (record counts, control totals) written last. Bank history 2021Q1 to 2026Q3 (23 quarters); campaigns 2022Q1 to 2026Q3 (19). **2026Q2 and 2026Q3 are held back** in the `holdback` volume and released by job `card_offer_release_holdback` for the live new-data demo.

| System | Files | Grain |
|---|---|---|
| Customer master (ECIF) | `ECIF_PARTY_DELTA_<date>.csv` (pipe-delimited; first quarter full, then new + changed parties) | party record |
| Core deposit system | `DEP_ACCT_<date>.csv` (new + status changes), `DEP_BAL_SNAP_<date>.csv` | account; account × quarter-end |
| Digital channel | `digital_activity_<date>.jsonl` | customer × quarter |
| Campaign tool | `GOLD_OFFER_DROP_<campaign>.csv`, `GOLD_OFFER_RESP_<campaign>_<delivery date>.csv` | offer; response |
| Vendor | `vendor_cohort_report_<campaign>.json` | campaign × one-dimension segment |
| Public | `cpi_food/CUUR0300SAF11.csv` (BLS layout) | month |
| Reference | `ref/branch_zip_region.csv`, `ref/branches.csv`, `ref/offer_code_map.csv` | ZIP; branch; offer code |

Same customer, different field names: `PARTY_ID` (number, ECIF), `CIF_NBR` (12-character zero-padded text, core deposit), `customerRef` (text, digital), `cust_ref` (campaign tool).

## 2. Population
About 300,000 customers by 2026Q3 (255,000 at 2021Q1, about 2,000 new per quarter), 18 invented branches in 11 real North Carolina towns, real ZIP codes mapped to a geography type (Urban 25%, Suburban 45%, Exurban 13%, Small City 12%, Rural 5%) and 5 banking regions. Names are random combinations of common first and last names; emails use reserved `example` domains; street names are invented. Income is log-normal by geography and age, grown 3.5% a year; credit score correlates with income and age. 6% opted out of marketing.

## 3. The planted mechanism (D15)
1. **Grocery pressure (real data).** Each quarter, pressure = grocery index ÷ its 2021Q1 level ÷ wage growth (3.5% a year) − 1. Households run down their buffers, so the driver is the **cumulative** pressure, scaled 0 to 1 (0 in 2021Q1, 1 in 2026Q3). It rises every quarter.
2. **Hidden household strain** = cumulative pressure × a personal sensitivity (log-normal, mean 1, never written to any file) × an income factor (Lower 1.2, Middle 1.0, Upper Middle 0.8, Affluent 0.3).
3. **Strain shows, with noise, in deposits only:** lower and negative checking net flow, savings and money market drawdown, lower checking balances, more NSF events.
4. **Acceptance.** Strain cohort = Suburban or Exurban, income $50K to $200K, credit Prime or Super Prime (at selection). For this cohort the Gas and Groceries rate follows the path `(alpha + beta × cumulative pressure) × season`, with alpha and beta solved so **Q2 2022 is 7.5% and Q2 2026 is 21.5%** (Q2 to Q2, like-for-like; the years between rise with grocery pressure). The accept COUNT per campaign is set from that path (exact on the two anchor campaigns, ±4% relative noise elsewhere); WHO accepts is a draw weighted by strain sensitivity, so deposit-visible strain still predicts acceptance. (Changed 2026-12-09: the first run drew accepts at random and landed at 6.8% / 20.7%.) Season: Q1 ×1.15, Q2 ×1.25, Q3 ×0.90, Q4 ×0.85. Everyone else: Gas and Groceries about 2.2% (small strain effect), Travel and Dining about 1.9%; Urban, Affluent, Super Prime Travel and Dining about 7% (flat). Credit tier factor: Super Prime 1.1, Prime 1.0, Near Prime 0.7. A customer who accepts is never offered again.
5. **Vendor selection** (does not see strain): 20,000 offers per campaign; 1,400 (7%) to the strain cohort, of which exactly 600 Gas and Groceries and 800 Travel and Dining; 1,500 to the urban affluent niche; the rest weighted towards higher income. Eligible: customer before the campaign, credit 660 or more, not opted out, no Gold card yet.
6. **Episodic spikes (F7, no mechanism).** 12 one-campaign spikes to 6% to 8.4% in cells outside the strain cohort and the niche: 4 in Q1, 4 in Q2, 2 in Q3, 2 in Q4; 8 Suburban, 2 Small City, 2 Urban; 8 Gas and Groceries, 4 Travel and Dining. Each is the largest cell (income band × credit tier) for its geography and offer that campaign, with at least 250 offers; a cell spikes at most twice, at least 2 years apart. Nothing in the data predicts them. (The 3 Exurban spikes first planned moved to Suburban: no Exurban cell reaches 250 offers.)
7. **Age never enters any planted rule** (reporting only, D8).

## 4. Planted data issues (D14)
| # | Issue | Expected pipeline action |
|---|---|---|
| a | 3% of persons have a second ECIF party (new ID; same name, birth date, address; email in other case or with spaces); half of them hold a later account under it | Dedupe to one customer; remap accounts |
| b | 2,400 accounts whose `CIF_NBR` matches no party | Quarantine |
| c | 2024Q2 response file sent twice (`_RESEND`) | Dedupe on `resp_id`; rerun adds no rows |
| d | Offer codes renamed from 2024Q1; 50 offers with unknown code `GLD_XX` | Map through `ref/offer_code_map.csv`; quarantine unknown |
| e | 150 responses for offers that do not exist; 100 dated before the offer drop | Quarantine |
| f | 2% of persons with a city spelling variant; 40 in Morrisville / 27560, not in the reference | Standardise; warn on unmapped |
| g | 2025Q2 balance file 1,200 rows short of its manifest | Control-total check flags it |
| late | 9,000 digital rows for 2025Q4 delivered in the 2026Q1 file | Use `periodEnd`, not the folder |
| public | October 2025 CPI published as `-` (real BLS gap) | Average the available months |

Everyday messiness: 4% missing income, 1.5% missing credit score, trailing spaces, mixed-case emails, ZIP+4 on 8% of persons.

## 5. What is NOT planted
No age effect, no channel effect, no branch effect, no vendor reporting error (the vendor-overstatement idea was dropped). Any such pattern found later is noise or a side effect of income, and must be reported that way.
