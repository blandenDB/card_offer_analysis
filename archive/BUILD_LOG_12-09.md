# Build Log: 2026-12-09 rows

Moved here word for word from `BUILD_LOG.md` on 2026-12-12 for the scorer's size limit.

| Date | Step | What failed | What I changed |
|---|---|---|---|
| 12-09 | Working rules (FEBAR_CONTEXT.md, CLAUDE.md, .gitignore); read-only access check | Nothing; schema did not exist yet (expected) | Added the CLI profile and repo owner to the rules |
| 12-09 | Use case: discovery questions, draft, AI challenge, source research | Wrong Q2 window; two different 5% targets mixed up; a real product name; regional gas prices fell after 2022 while acceptance rose | Fixed the quarter; split the targets (5% acceptance vs +8% new cards by year 3); generic system names; grocery-led story, gas removed; sources S1-S4; invented vendor-fee split dropped |
| 12-09 | Build design: 13 decisions, all option A; EVAL_PROTOCOL.md committed before any data | CLI printed text before its JSON | Parse from the first bracket |
| 12-09 | Data generator, answer-key verifier, release job | FRED timed out; BLS API v1 ignored the start year; no local pandas; story cohort came out 6.8% / 20.7% (accepters leave the pool, ~700 offers per campaign = ±1.5 pts of chance) | BLS API v2; local venv test (22/22, byte-identical rerun); I set 7.5% and 21.5% as Q2 2022 and Q2 2026 and asked for one-off 5%+ spikes: accept counts set from the path, who accepts still weighted by strain; 12 spikes (no Exurban cell reaches 250 offers). 26/26 checks |
| 12-09 | Lakeflow pipeline (bronze, silver with AUTO CDC, expectations and quarantine, reconciliation, gold) | Spark skips files starting with `_`, so `_manifest.json` never loaded; 316 extra quarantined accounts (duplicate parties held back) | Manifests renamed; 135 files reconciled, 1 planted break; rerun: 36/36 tables unchanged; the 316 cleared after release |
| 12-09 | Governance: entitlements, row filter and masks, tags, grants, persona and non-admin tests | Shared-account tag policies block pii, sensitivity and data_layer values; UC cannot grant to workspace-local groups; a SQL task splits at semicolons; run_as needs servicePrincipal.user; the SP needed workspace-access; my SQL helper misread empty results | class.* and arkterus_* tag keys; grants generated per principal in Python; roles fixed; masks and filter differ per persona; protected read and probe both denied until the probe alone was granted; all SP grants removed |
