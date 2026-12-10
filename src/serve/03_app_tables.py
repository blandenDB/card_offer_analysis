"""Native Lakebase tables for the human-owned columns, plus a trigger-written change history.
Refreshes only INSERT missing business keys (ON CONFLICT DO NOTHING), so human edits survive
every refresh. Auth: an OAuth database credential from the SDK, used as the Postgres password
with sslmode=require (never a stored password). Optionally grants the app's service principal
the minimum it needs. Prints a JSON summary (counts by status)."""

import argparse
import json

import psycopg
from databricks.sdk import WorkspaceClient
from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--project", required=True)
ap.add_argument("--app_sp", default="", help="application ID of the app's service principal (grants)")
a = ap.parse_args()
S = f"{a.catalog}.{a.schema}"
EP = f"projects/{a.project}/branches/production/endpoints/primary"
w = WorkspaceClient()
spark = SparkSession.builder.getOrCreate()

DDL = """
CREATE SCHEMA IF NOT EXISTS app;
CREATE TABLE IF NOT EXISTS app.target_profile (
  profile_key  text PRIMARY KEY,
  campaign_cd  text NOT NULL,
  status       text NOT NULL DEFAULT 'PROPOSED' CHECK (status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'ON_HOLD')),
  owner        text,
  notes        text,
  due_date     date,
  proposed_at  timestamptz NOT NULL DEFAULT now(),
  decided_at   timestamptz,
  updated_by   text,
  updated_at   timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS app.writeup_review (
  campaign_cd  text PRIMARY KEY,
  status       text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'APPROVED', 'CHANGES_REQUESTED')),
  reviewer     text,
  edited_text  text,
  notes        text,
  updated_by   text,
  updated_at   timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS app.change_history (
  id           bigserial PRIMARY KEY,
  table_name   text NOT NULL,
  business_key text NOT NULL,
  field        text NOT NULL,
  old_value    text,
  new_value    text,
  changed_by   text,
  changed_at   timestamptz NOT NULL DEFAULT now());
CREATE OR REPLACE FUNCTION app.touch() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := now(); RETURN NEW; END $$;
-- TG_ARGV[0] = business key column; TG_ARGV[1..] = human-owned columns to track
CREATE OR REPLACE FUNCTION app.log_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE k text; o text; n text; who text; i int;
BEGIN
  EXECUTE format('SELECT ($1).%I::text', TG_ARGV[0]) INTO k USING NEW;
  who := coalesce(NEW.updated_by, current_user);
  IF TG_OP = 'INSERT' THEN
    INSERT INTO app.change_history (table_name, business_key, field, old_value, new_value, changed_by)
    VALUES (TG_TABLE_NAME, k, 'created', NULL, NEW.status, who);
    RETURN NEW;
  END IF;
  FOR i IN 1 .. TG_NARGS - 1 LOOP
    EXECUTE format('SELECT ($1).%I::text, ($2).%I::text', TG_ARGV[i], TG_ARGV[i]) INTO o, n USING OLD, NEW;
    IF o IS DISTINCT FROM n THEN
      INSERT INTO app.change_history (table_name, business_key, field, old_value, new_value, changed_by)
      VALUES (TG_TABLE_NAME, k, TG_ARGV[i], o, n, who);
    END IF;
  END LOOP;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS tp_touch ON app.target_profile;
CREATE TRIGGER tp_touch BEFORE UPDATE ON app.target_profile FOR EACH ROW EXECUTE FUNCTION app.touch();
DROP TRIGGER IF EXISTS tp_history ON app.target_profile;
CREATE TRIGGER tp_history AFTER INSERT OR UPDATE ON app.target_profile FOR EACH ROW
  EXECUTE FUNCTION app.log_change('profile_key', 'status', 'owner', 'notes', 'due_date');
DROP TRIGGER IF EXISTS wr_touch ON app.writeup_review;
CREATE TRIGGER wr_touch BEFORE UPDATE ON app.writeup_review FOR EACH ROW EXECUTE FUNCTION app.touch();
DROP TRIGGER IF EXISTS wr_history ON app.writeup_review;
CREATE TRIGGER wr_history AFTER INSERT OR UPDATE ON app.writeup_review FOR EACH ROW
  EXECUTE FUNCTION app.log_change('campaign_cd', 'status', 'reviewer', 'edited_text', 'notes');
"""


def connect():
    ep = w.postgres.get_endpoint(name=EP)
    cred = w.postgres.generate_database_credential(endpoint=EP)  # short-lived OAuth token, one per connection
    return psycopg.connect(host=ep.status.hosts.host, dbname="card_offer", user=w.current_user.me().user_name,
                           password=cred.token, sslmode="require")


profiles = [(r["profile_key"], r["campaign_cd"]) for r in spark.table(f"{S}.srv_target_profile").select("profile_key", "campaign_cd").collect()]
writeups = [r["campaign_cd"] for r in spark.table(f"{S}.srv_writeup_draft").select("campaign_cd").collect()]
with connect() as conn, conn.cursor() as cur:
    cur.execute(DDL)
    new_p = 0
    for key, camp in profiles:
        cur.execute("""INSERT INTO app.target_profile (profile_key, campaign_cd, status, due_date, updated_by)
                       VALUES (%s, %s, 'PROPOSED', current_date + 14, 'lakebase_sync job')
                       ON CONFLICT (profile_key) DO NOTHING""", (key, camp))
        new_p += cur.rowcount
    new_w = 0
    for camp in writeups:
        cur.execute("""INSERT INTO app.writeup_review (campaign_cd, status, updated_by) VALUES (%s, 'DRAFT', 'lakebase_sync job')
                       ON CONFLICT (campaign_cd) DO NOTHING""", (camp,))
        new_w += cur.rowcount
    granted = False
    if a.app_sp:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (a.app_sp,))
        if cur.fetchone():
            sp = a.app_sp.replace('"', "")
            for stmt in [f'GRANT USAGE ON SCHEMA app TO "{sp}"',
                         f'GRANT SELECT, INSERT, UPDATE ON app.target_profile, app.writeup_review TO "{sp}"',
                         f'GRANT SELECT, INSERT ON app.change_history TO "{sp}"',
                         f'GRANT USAGE ON SEQUENCE app.change_history_id_seq TO "{sp}"',
                         f'GRANT USAGE ON SCHEMA {a.schema} TO "{sp}"',
                         f'GRANT SELECT ON ALL TABLES IN SCHEMA {a.schema} TO "{sp}"']:
                cur.execute(stmt)
            granted = True
    cur.execute("SELECT status, count(*) FROM app.target_profile GROUP BY status ORDER BY status")
    by_status = dict(cur.fetchall())
    cur.execute("SELECT count(*) FROM app.change_history")
    hist = cur.fetchone()[0]
    conn.commit()
print(json.dumps({"profiles_in_gold": len(profiles), "profiles_inserted": new_p, "writeups_inserted": new_w,
                  "target_profile_by_status": by_status, "history_rows": hist, "app_sp_granted": granted}))
