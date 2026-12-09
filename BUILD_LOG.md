# Build Log

| Date | What I tried | What failed | What I changed and why |
|---|---|---|---|
| 2026-12-09 | Asked the AI to write FEBAR_CONTEXT.md (working rules), CLAUDE.md (pointer) and .gitignore before building anything. | Nothing. | Added the confirmed CLI profile and repo owner to section 4 so later sessions do not have to ask again. |
| 2026-12-09 | Read-only access check: `databricks auth describe --profile febar`, `current-user me`, `catalogs get c360_bank`, `schemas get c360_bank.card_offer_analysis`. | The schema does not exist yet (expected). | None; the bundle will create the schema in the first build step. |
