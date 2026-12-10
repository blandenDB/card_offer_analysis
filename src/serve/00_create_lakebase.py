"""One-time setup: create the Lakebase Autoscaling project and the card_offer database (rerun-safe).
Usage: python src/serve/00_create_lakebase.py --profile <cli profile> [--project card-offer-lakebase]"""
import argparse
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import postgres as pg

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--project", default="card-offer-lakebase")
a = ap.parse_args()
w = WorkspaceClient(profile=a.profile)
if a.project not in [p.name.split("/")[-1] for p in w.postgres.list_projects()]:
    op = w.postgres.create_project(project=pg.Project(), project_id=a.project)
    op.wait() if hasattr(op, "wait") else None
branch = f"projects/{a.project}/branches/production"
me = w.current_user.me().user_name
role = [r.name for r in w.postgres.list_roles(parent=branch) if r.status and getattr(r.status, "postgres_role", None) == me][0]
if "card_offer" not in [d.status.postgres_database for d in w.postgres.list_databases(parent=branch) if d.status]:
    op = w.postgres.create_database(parent=branch, database_id="card-offer",
                                    database=pg.Database(spec=pg.DatabaseDatabaseSpec(postgres_database="card_offer", role=role)))
    op.wait() if hasattr(op, "wait") else None
print({"project": a.project, "branch": branch, "database": "card_offer"})
