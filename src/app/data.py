"""Data layer for the Gold Card Offers app (no UI code, so tests call the same functions).

- Gold (Unity Catalog) is read through the SQL warehouse with the SIGNED-IN USER's token,
  so grants, the region row filter and the masks apply per person.
- Operational records come from Lakebase with the app's service principal (cohort-level
  data only); human actions are written there and a trigger records the history.
- Genie is called with the signed-in user's token.
All IDs come from the environment (app resources via valueFrom); nothing is hard-coded.
"""

import os
import time

import pandas as pd
import psycopg
import requests
from databricks import sql as dbsql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

S = "c360_bank.card_offer_analysis"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
GENIE_SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")
PROJECT = os.environ.get("LAKEBASE_PROJECT", "card-offer-lakebase")
PG_DATABASE = os.environ.get("PGDATABASE", "card_offer")
ENDPOINT = f"projects/{PROJECT}/branches/production/endpoints/primary"

STATUSES = ["PROPOSED", "APPROVED", "REJECTED", "ON_HOLD"]
WRITEUP_STATUSES = ["DRAFT", "APPROVED", "CHANGES_REQUESTED"]


def host():
    h = os.environ.get("DATABRICKS_HOST") or Config().host
    return h if h.startswith("http") else f"https://{h}"


# ---------------------------------------------------------------- Unity Catalog (user token)
def uc_query(token, sql, params=None):
    """One connection per call; parameterised (:name markers)."""
    with dbsql.connect(server_hostname=host().replace("https://", ""), http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
                       access_token=token) as conn, conn.cursor() as cur:
        cur.execute(sql, params or {})
        cols = [c[0] for c in cur.description]
        return pd.DataFrame([tuple(r) for r in cur.fetchall()], columns=cols)  # no pyarrow needed


def my_persona(token):
    df = uc_query(token, f"SELECT {S}.f_my_persona() AS p")
    raw = df["p"].iloc[0] or ""
    pairs = [x.split(":", 1) for x in raw.split(",") if ":" in x]
    personas = {p for p, _ in pairs}
    regions = sorted({r for _, r in pairs})
    return {"personas": personas, "regions": regions,
            "can_approve": "P1_EXECUTIVE" in personas,
            "can_propose": bool(personas & {"P1_EXECUTIVE", "P2_REGIONAL_ANALYST"}),
            "label": ", ".join(sorted(personas)) or "no entitlement"}


def overview(token):
    """Campaign results screen: all three queries in one round trip each."""
    summary = uc_query(token, f"""SELECT campaign_cd, campaign_qtr, campaign_year, campaign_quarter, offer_variant, offers, accepts,
                                         accepts / offers AS rate FROM {S}.gold_campaign_summary ORDER BY campaign_qtr""")
    latest = summary["campaign_qtr"].max()
    extra = uc_query(token, f"""SELECT
        (SELECT count(*) FROM {S}.gold_cohort_acceptance WHERE campaign_qtr = :q AND offers >= 100 AND accepts / offers >= 0.05) AS cohorts_above,
        (SELECT count(*) FROM {S}.gold_cohort_acceptance WHERE campaign_qtr = :q AND offers >= 100) AS cohorts_scored,
        (SELECT vendor_rate_pct FROM {S}.gold_vendor_vs_bank WHERE campaign_cd = :c AND dimension = 'Total') AS vendor_pct,
        (SELECT bank_rate_pct FROM {S}.gold_vendor_vs_bank WHERE campaign_cd = :c AND dimension = 'Total') AS bank_pct""",
                     {"q": latest, "c": f"GLD-{latest}"})
    return summary, latest, extra.iloc[0].to_dict()


def cohorts(token, offer):
    return uc_query(token, f"""SELECT campaign_qtr, campaign_quarter, cohort_label, offers, accepts, accepts / offers AS rate
                                FROM {S}.gold_cohort_acceptance WHERE offer_variant = :o ORDER BY campaign_qtr""", {"o": offer})


def cohort_drilldown(token, offer, geo, income, credit):
    """offer_detail carries the region row filter: each person sees only their regions."""
    return uc_query(token, f"""SELECT banking_region, channel, count(*) AS offers, sum(accepted) AS accepts, avg(accepted) AS rate
                                FROM {S}.offer_detail
                                WHERE offer_variant = :o AND geo_type = :g AND income_band = :i AND credit_tier = :c
                                GROUP BY banking_region, channel ORDER BY banking_region, channel""",
                    {"o": offer, "g": geo, "i": income, "c": credit})


# ---------------------------------------------------------------- Lakebase (app service principal)
def pg_connect():
    w = WorkspaceClient()
    ep = w.postgres.get_endpoint(name=ENDPOINT)
    cred = w.postgres.generate_database_credential(endpoint=ENDPOINT)  # short-lived OAuth token
    user = os.environ.get("PGUSER") or w.config.client_id or w.current_user.me().user_name
    return psycopg.connect(host=os.environ.get("PGHOST") or ep.status.hosts.host, dbname=PG_DATABASE, user=user,
                           password=cred.token, sslmode="require")


def pg_frame(sql, params=None):
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def target_profiles():
    return pg_frame("""SELECT s.profile_key, s.reportable_rank, s.cohort_label, s.offer_label, s.offer_variant, s.geo_type, s.income_band,
                              s.credit_tier, s.eligible_customers, s.expected_rate, s.above_threshold, s.top_drivers, s.model_version,
                              s.ai_why, s.ai_next_action, s.ai_explanation_type, s.ai_caveat, s.ai_number_check_pass, s.ai_prompt_version,
                              s.refreshed_at, t.status, t.owner, t.notes, t.due_date, t.updated_by, t.updated_at
                       FROM card_offer_analysis.lb_target_profile_scores s JOIN app.target_profile t USING (profile_key)
                       ORDER BY s.reportable_rank""")


def profile_evidence(profile_key, offer, geo, income, credit):
    hist = pg_frame("""SELECT campaign_qtr, offers, accepts, accept_rate FROM card_offer_analysis.lb_cohort_history
                       WHERE offer_variant = %s AND geo_type = %s AND income_band = %s AND credit_tier = %s
                       ORDER BY campaign_qtr""", (offer, geo, income, credit))
    changes = pg_frame("""SELECT field, old_value, new_value, changed_by, changed_at FROM app.change_history
                          WHERE table_name = 'target_profile' AND business_key = %s ORDER BY id DESC""", (profile_key,))
    return hist, changes


def update_profile(persona, profile_key, status, owner, notes, due_date, user):
    """App-enforced rule: P1 may set any status; P2 may propose or hold and edit owner, notes, due date; others view only."""
    if not persona["can_propose"]:
        raise PermissionError("view only")
    if status in ("APPROVED", "REJECTED") and not persona["can_approve"]:
        raise PermissionError("only an executive can approve or reject")
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE app.target_profile SET status = %s, owner = %s, notes = %s, due_date = %s, updated_by = %s,
                              decided_at = CASE WHEN %s IN ('APPROVED', 'REJECTED') THEN now() ELSE decided_at END
                       WHERE profile_key = %s""", (status, owner or None, notes or None, due_date, user, status, profile_key))
        n = cur.rowcount
        conn.commit()
    return n


def writeups():
    return pg_frame("""SELECT d.campaign_cd, d.headline, d.summary, d.key_findings, d.cohorts_to_watch_json, d.next_actions, d.caveats,
                              d.number_check_pass, d.prompt_version, d.model, d.generated_at,
                              r.status, r.reviewer, r.edited_text, r.notes, r.updated_by, r.updated_at
                       FROM card_offer_analysis.lb_writeup_draft d JOIN app.writeup_review r USING (campaign_cd)
                       ORDER BY d.campaign_cd DESC""")


def update_writeup(persona, campaign_cd, status, reviewer, edited_text, notes, user):
    if not persona["can_propose"]:
        raise PermissionError("view only")
    if status == "APPROVED" and not persona["can_approve"]:
        raise PermissionError("only an executive can approve")
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE app.writeup_review SET status = %s, reviewer = %s, edited_text = %s, notes = %s, updated_by = %s
                       WHERE campaign_cd = %s""", (status, reviewer or None, edited_text or None, notes or None, user, campaign_cd))
        n = cur.rowcount
        conn.commit()
    return n


# ---------------------------------------------------------------- Genie (user token)
def genie_ask(token, question, timeout_s=120):
    base = f"{host()}/api/2.0/genie/spaces/{GENIE_SPACE_ID}"
    hdr = {"Authorization": f"Bearer {token}"}
    r = requests.post(f"{base}/start-conversation", headers=hdr, json={"content": question}, timeout=30)
    r.raise_for_status()
    cid, mid = r.json()["conversation_id"], r.json()["message_id"]
    deadline = time.time() + timeout_s
    msg = {}
    while time.time() < deadline:
        msg = requests.get(f"{base}/conversations/{cid}/messages/{mid}", headers=hdr, timeout=30).json()
        if msg.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
            break
        time.sleep(2)
    out = {"status": msg.get("status"), "text": None, "sql": None, "table": None}
    for att in msg.get("attachments") or []:
        if att.get("text"):
            out["text"] = att["text"].get("content")
        if att.get("query"):
            out["sql"] = att["query"].get("query")
            out["text"] = out["text"] or att["query"].get("description")
            qr = requests.get(f"{base}/conversations/{cid}/messages/{mid}/attachments/{att['attachment_id']}/query-result",
                              headers=hdr, timeout=30).json()
            sr = qr.get("statement_response", {})
            cols = [c["name"] for c in sr.get("manifest", {}).get("schema", {}).get("columns", [])]
            out["table"] = pd.DataFrame(sr.get("result", {}).get("data_array", []) or [], columns=cols)
    return out
