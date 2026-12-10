"""Row counts of every table in the schema (and Lakebase app tables) -> JSON on stdout. Read-only."""
import json, sys
sys.path.insert(0, "tools")
from dbsql import run_sql
P = sys.argv[1]; S = "c360_bank.card_offer_analysis"
_, t = run_sql(f"SELECT table_name FROM c360_bank.information_schema.tables WHERE table_schema = 'card_offer_analysis' AND table_type <> 'VIEW' AND table_name NOT LIKE 'lb_%' AND table_name NOT LIKE '__materialization%' AND table_name NOT LIKE 'event_log%' ORDER BY 1", P)
names = [r[0] for r in t]
q = " UNION ALL ".join(f"SELECT '{n}' AS t, count(*) AS n FROM {S}.{n}" for n in names)
_, r = run_sql(q, P)
print(json.dumps({x: int(y) for x, y in r}))
