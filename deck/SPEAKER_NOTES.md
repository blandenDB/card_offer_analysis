# Deck: speaker notes

Speaker notes for `deck/deck.pdf` (also in the Google Slides file). Marked [YOUR WORDS]: the presenter rewrites them.

**1. Arkterus Bank can choose its own Gold card targets**
[YOUR WORDS] Purpose: set the change in one line. Talk track: today the vendor picks who gets a Gold card offer; this shows the bank can pick its own targets from its own data, and prove it. Evidence: all bank data is synthetic; grocery prices are public BLS data. Transition: here is the answer up front. Likely question: is this real data? No, synthetic, built to behave like the bank's.

**2. The bank's own data finds who the vendor misses**
[YOUR WORDS] Purpose: the answer before the detail. Talk track: three numbers. The bank's best responders are suburban middle-class households on Gas and Groceries, up from 7.5% to 21.5%, yet they get 7% of offers. The bank's own model ranks offers better than a good dashboard (5.89% vs 5.49%, CI +0.14 to +0.65 points). And the next campaign's 20,000-customer list is ready from cohorts the bank approved. Evidence: 00, 05, 09. Transition: why this matters now. Likely question: why not just ask the vendor to change? Because the bank cannot see or check the vendor's logic.

**3. $3.8M spent at breakeven, with the signal unexplained**
[YOUR WORDS] Purpose: one number for the pain and the reasons to act now. Talk track: $3.8M over 19 campaigns at roughly breakeven; the latest campaign was 2.5%. The bank's strongest signal is unexplained, the board wants growth, and examiners expect explainable selection criteria. Evidence: USE_CASE.md sections 2 and 3, sources S3 and S4. Transition: what changes. Likely question: is 3% really breakeven? It is the bank's own figure: $200K per 20,000 offers is about $333 a card.

**4. From the vendor's black box to a bank-owned process**
[YOUR WORDS] Purpose: before and after in four rows. Talk track: targeting, insight depth, time to insight, trust. Evidence: USE_CASE.md section 5. Transition: how it works as one flow. Likely question: does the vendor go away? No, it still sends the offers; the bank decides who gets them.

**5. Six sources in; only two decisions need a person**
[YOUR WORDS] Purpose: the whole system in one picture. Talk track: quarterly files land; the pipeline checks them with 22 rules, quarantines bad rows and reconciles every file; Unity Catalog governs the gold tables; the model scores customers and GenAI drafts the write-up; Lakebase holds decisions. A person approves target profiles and the write-up; everything else is one 12-task job. Evidence: 01, 09. Transition: what you are about to see. Likely question: what happens when a file is wrong? The rows go to quarantine with a reason, and a reconciliation break shows up (1 planted break was caught).

**6. What you'll see: four stops in the app**
[YOUR WORDS] Purpose: set up the demo so the audience knows what to look for. Talk track: four stops, one thing to watch at each. Evidence: 10 (12 rows for an executive vs 3 for a regional analyst), 07, 08. Transition: what each leader gets. Likely question: can I ask my own question? Yes, in Ask Genie.

**7. Each leader gets their own KPIs moved**
[YOUR WORDS] Purpose: put each leader's own KPI on the slide. Talk track: for the CDO, acceptance against the 5% threshold and the board target; for the EVP, how much the team can analyse itself and how fast. Evidence: 05, 08, HEADLINES. Transition: what it is worth. Likely question: is 9 of 106 a forecast? Yes, a model forecast for the next campaign, not a result.

**8. The value case, with every assumption shown**
[YOUR WORDS] Purpose: value with nothing hidden. Talk track: $533K comes from moving acceptance from 3% to 5% at the bank's own breakeven value per card; $120K is analyst time and only counts once the drafts pass review, which they do not yet; the board target is met with headroom at 5%. No saving is claimed on the vendor fee. Evidence: USE_CASE.md section 6, HEADLINES value case. Transition: why you can trust it. Likely question: can the bank really fill 20,000 offers at 5%? The next list's model forecast averages 9.2%, but that is a forecast, which is why we propose a pilot.

**9. Trust it: governed, tested and honest about limits**
[YOUR WORDS] Purpose: earn trust by showing limits as well as wins. Talk track: governance applies in every tool; the tests were fixed before results, and two claims failed and are reported as failed; the GenAI drafts did not pass the rules, so a person reviews them; every file, change and list is traceable. Evidence: 06, 05, 01, 07. Transition: the platform on one page. Likely question: what failed exactly? The cash-flow strain gain was 0.0069 AUC against a 0.01 rule, and grocery prices moved opposite to acceptance.

**10. One platform, end to end, for the technical team**
[YOUR WORDS] Purpose: the one-page view for the technical buyer. Talk track: four layers on one platform, deployed as code. Evidence: README how it works, BUILD_PLAN.md. Transition: how to prove it with your data. Likely question: why logistic regression? Reason codes for every customer, which fair-lending review expects.

**11. A bounded pilot proves it on real offers**
[YOUR WORDS] Purpose: a low-risk next step with a clear pass mark. Talk track: phase 1 changes nothing for customers and shows the bank's scores next to the vendor's; phase 2 splits one campaign so the comparison is fair; the pass mark is written now, before the pilot. Evidence: EVAL_PROTOCOL.md approach. Transition: close. Likely question: how long? Two campaigns, so two quarters.

**12. Next quarter's Gold card targets can come from the bank's own data**
[YOUR WORDS] Purpose: close on the change and the decision. Talk track: the bank can see its best customers, choose its own targets, and prove the result; the ask is the two-phase pilot. Transition: questions. Likely question: what do you need from us this week? A campaign operations owner and a fair-lending reviewer for phase 1.
