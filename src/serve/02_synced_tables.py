"""Create the Lakebase synced tables (snapshot mode) if missing, then run a sync and wait.
UC name c360_bank.card_offer_analysis.<lb table> = Postgres table card_offer_analysis.<lb table>
in database card_offer on the production branch. Rerun-safe. Prints a JSON summary."""

import argparse
import json
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import postgres as pg

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--project", required=True)
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
BRANCH = f"projects/{a.project}/branches/production"
w = WorkspaceClient()
SYNCED = {  # lakebase table: (source, primary key)
    "lb_target_profile_scores": ("srv_target_profile", ["profile_key"]),
    "lb_campaign_summary": ("srv_campaign_summary", ["summary_key"]),
    "lb_cohort_history": ("srv_cohort_history", ["history_key"]),
    "lb_writeup_draft": ("srv_writeup_draft", ["campaign_cd"]),
}
out = {}
for lb, (src, pk) in SYNCED.items():
    full = f"{S}.{lb}"
    try:
        st = w.postgres.get_synced_table(name=f"synced_tables/{full}")
        created = False
    except Exception:
        spec = pg.SyncedTableSyncedTableSpec(
            branch=BRANCH, postgres_database="card_offer", source_table_full_name=f"{S}.{src}", primary_key_columns=pk,
            scheduling_policy=pg.SyncedTableSyncedTableSpecSyncedTableSchedulingPolicy.SNAPSHOT,
            create_database_objects_if_missing=True,
            new_pipeline_spec=pg.NewPipelineSpec(storage_catalog=a.catalog, storage_schema=a.schema))
        op = w.postgres.create_synced_table(synced_table=pg.SyncedTable(spec=spec), synced_table_id=full)
        st = op.wait() if hasattr(op, "wait") else op
        created = True
    out[lb] = {"created_now": created, "pipeline_id": st.status.pipeline_id if st.status else None}

# run each snapshot sync and wait
for lb, info in out.items():
    if info["pipeline_id"]:
        try:
            w.pipelines.start_update(pipeline_id=info["pipeline_id"], full_refresh=False)
        except Exception as e:  # an update started by creation may still be running
            info["start_note"] = str(e)[:120]
deadline = time.time() + 1800
for lb, info in out.items():
    while info["pipeline_id"] and time.time() < deadline:
        ups = w.pipelines.list_updates(pipeline_id=info["pipeline_id"], max_results=1).updates or []
        state = ups[0].state.value if ups and ups[0].state else None
        if state in ("COMPLETED", "FAILED", "CANCELED"):
            info["last_update_state"] = state
            break
        time.sleep(15)
    st = w.postgres.get_synced_table(name=f"synced_tables/{S}.{lb}")
    info["detailed_state"] = st.status.detailed_state.value if st.status and st.status.detailed_state else None
print(json.dumps({"synced_tables": out}))
