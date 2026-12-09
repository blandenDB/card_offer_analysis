# Decisions

[YOUR WORDS] Rewrite every entry below in your own words.

## D1 (2026-12-09): Workspace and catalog
- **Decision:** Reuse my existing FEVM workspace (CLI profile `febar`) and the `c360_bank` catalog, with a new schema `card_offer_analysis`.
- **Options considered:** reuse the existing workspace; provision a new FEVM workspace.
- **Why:** [YOUR WORDS]

## D2 (2026-12-09): Repository
- **Decision:** Public GitHub repo owned by `blandenDB`.
- **Options considered:** public repo under `blandenDB`; private repo under my EMU account connected through the submission form.
- **Why:** [YOUR WORDS]

## D3 (2026-12-09): Campaign calendar
- **Decision:** 19 quarterly campaigns on calendar quarters, Q1 2022 to Q3 2026 (ending 2026-09-30). 5%+ spikes happen most in Q2 (April to June) and Q1, less often in Q3 and Q4.
- **Options considered:** calendar quarters; a campaign window that runs past quarter end.
- **Why:** [YOUR WORDS]

## D4 (2026-12-09): Two separate targets
- **Decision:** "5% acceptance threshold" means a cohort's acceptance rate in one campaign (3% is breakeven). "Board target: +8% new cards by year 3" means growth in total new Gold cards.
- **Options considered:** one combined 5% target; two named targets.
- **Why:** [YOUR WORDS]

## D5 (2026-12-09): Source system names
- **Decision:** Customer master (ECIF), core deposit system, digital channel, campaign tool. No commercial product names.
- **Options considered:** the real product names; generic labels.
- **Why:** [YOUR WORDS]

## D6 (2026-12-09): Offer-level response data
- **Decision:** The campaign tool holds one row per offer sent (customer, offer variant, channel, accepted yes or no), not only the vendor's cohort summary.
- **Options considered:** offer-level file; vendor cohort summary only.
- **Why:** [YOUR WORDS]

## D7 (2026-12-09): Public price data to test the cost-of-living claim
- **Decision:** Join the public BLS food-at-home price series (South region) to the campaign data so the cost-of-living explanation can be tested, not just planted. Gas prices were dropped (see D10).
- **Options considered:** synthetic bank data only; add public CPI and gas price series; grocery prices only.
- **Why:** [YOUR WORDS]

## D8 (2026-12-09): Age and fair lending
- **Decision:** Age group is used for reporting only, never as a model feature or a targeting rule.
- **Options considered:** use age in scoring; reporting only; drop age.
- **Why:** [YOUR WORDS]

## D9 (2026-12-09): AI approach
- **Decision:** Both. ML: a propensity model per Gold offer (Gas and Groceries, Travel and Dining). GenAI: a drafted quarterly campaign write-up that the analyst edits and approves.
- **Options considered:** ML only; GenAI only; both.
- **Why:** [YOUR WORDS]

## D10 (2026-12-09): Cost-of-living story is grocery-led
- **Decision:** The story is grocery price pressure (food-at-home prices in the South rose 27.8% from January 2021 to October 2026). Gas prices are removed from the story and the data.
- **Options considered:** two-phase (2022 gas peak, then grocery inflation); grocery-led with gas kept as a failed check; grocery-led with gas removed; all-items CPI only.
- **Why:** [YOUR WORDS] (regional gas prices peaked in 2022 and fell every year after, so they do not track a trend that rose every year)

## D11 (2026-12-09): Value-case numbers
- **Decision:** $333 per accepted card (from the 3% breakeven: $200K / 600 cards); 5 analysts spend up to 3 weeks per quarter on vendor write-ups ($120K/yr saving at two thirds less). The vendor analytics fee row is dropped; buy vs build stays qualitative.
- **Options considered:** keep, replace or drop each assumed number.
- **Why:** [YOUR WORDS]
