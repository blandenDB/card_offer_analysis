"""Gold Card Offers: Databricks App (Streamlit) for the Chief Data Officer and the EVP - Data Analytics.

Four tabs (Campaign results, Cohort explorer, Target profiles, Quarterly write-up) and an Ask Genie
panel. Gold data is read with the signed-in user's token (Unity Catalog policies apply per person);
decisions are written to Lakebase. Theme: light, navy and teal (D30)."""

import json
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

import data as d

NAVY, TEAL, AMBER, GREY = "#1B2A4A", "#0F8B8D", "#E0A100", "#B0B7C3"
ICE, ROSE, CRIMSON = "#BFE3F5", "#F2A7B0", "#B3122E"  # heat map: below 3%, 3% to 5%, 5% or more
OFFERS = {"Gas and Groceries (3% cashback)": "GAS_GROCERIES", "Travel and Dining (5x points)": "TRAVEL_DINING"}

st.set_page_config(page_title="Gold Card Offers", layout="wide")
st.markdown(f"""<style>
h1, h2, h3 {{ color: {NAVY}; }}
.source {{ color: #5B6B80; font-size: 0.8rem; }}
.journey {{ display: flex; gap: 6px; flex-wrap: wrap; margin: 4px 0 12px 0; }}
.journey div {{ background: #F3F6F9; border-left: 4px solid {TEAL}; padding: 6px 10px; font-size: 0.8rem; color: {NAVY}; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; background: #E6F3F3; color: {NAVY}; font-size: 0.8rem; }}
.ai {{ background: #FFF8E6; border-left: 4px solid {AMBER}; padding: 8px 12px; }}
</style>""", unsafe_allow_html=True)

headers = st.context.headers
TOKEN = headers.get("X-Forwarded-Access-Token")
EMAIL = headers.get("X-Forwarded-Email") or "unknown user"
if not TOKEN:
    st.error("No user token was forwarded. Open the app through Databricks so it can act with your own access.")
    st.stop()


@st.cache_data(ttl=300, show_spinner=False)
def cached(name, _token, user, *args):
    """Cache per user (the user is part of the key, the token is not), so nobody sees another person's result."""
    return getattr(d, name)(_token, *args)


@st.cache_data(ttl=30, show_spinner=False)
def cached_pg(name, *args):
    return getattr(d, name)(*args)


def source(text):
    st.markdown(f"<div class='source'>Source: {text}</div>", unsafe_allow_html=True)


def blank(v):
    """Missing values from pandas (None, NaN, NaT) shown as empty, never as the text 'nan'."""
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else v


def pct(x, nd=1):
    return "n/a" if x is None or pd.isna(x) else f"{100 * float(x):.{nd}f}%"


persona = cached("my_persona", TOKEN, EMAIL)
st.markdown(f"# Gold Card Offer Analysis  <span class='badge'>{persona['label']}"
            f"{' / ' + ', '.join(persona['regions']) if persona['regions'] else ''}</span>", unsafe_allow_html=True)
st.markdown("<div class='journey'><div>1. Quarterly files land (customer, deposits, digital, campaigns, vendor, BLS prices)</div>"
            "<div>2. Lakeflow pipeline: bronze, silver, gold; 22 quality rules; quarantine; reconciliation</div>"
            "<div>3. Unity Catalog: grants, region filter, masks, lineage</div>"
            "<div>4. Propensity model per offer (MLflow, Unity Catalog)</div>"
            "<div>5. Lakebase: target profiles and decisions</div><div>6. This app and Genie</div></div>", unsafe_allow_html=True)

if st.button("Refresh my access", help="Re-reads your persona and data (use after an access change)"):
    st.cache_data.clear()
    st.rerun()

main = st.container()

with main:
    t1, t2, t3, t4, t5 = st.tabs(["Campaign results", "Cohort explorer", "Target profiles", "Quarterly write-up", "Ask Genie"])

    # ---------------------------------------------------------- 1. Campaign results (CDO)
    with t1:
        summary, latest, extra = cached("overview", TOKEN, EMAIL)
        allr = summary[(summary.campaign_qtr == latest) & (summary.offer_variant == "ALL")].iloc[0]
        gg = summary[(summary.campaign_qtr == latest) & (summary.offer_variant == "GAS_GROCERIES")].iloc[0]
        td = summary[(summary.campaign_qtr == latest) & (summary.offer_variant == "TRAVEL_DINING")].iloc[0]
        st.subheader(f"Latest campaign: GLD-{latest}")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Acceptance rate", pct(allr.rate), f"{100 * (allr.rate - 0.03):+.1f} pts vs 3% breakeven")
        c2.metric("Cards accepted", f"{int(allr.accepts):,}", f"of {int(allr.offers):,} offers", delta_color="off")
        c3.metric("Gas and Groceries", pct(gg.rate), f"Travel and Dining {pct(td.rate)}", delta_color="off")
        c4.metric("Cohorts at or above 5%", f"{int(extra['cohorts_above'])}", f"of {int(extra['cohorts_scored'])} with 100+ offers", delta_color="off")
        c5.metric("Vendor report vs bank", f"{float(extra['vendor_pct']):.2f}%", f"bank {float(extra['bank_pct']):.2f}%", delta_color="off")
        trend = summary.assign(offer=summary.offer_variant.map({"GAS_GROCERIES": "Gas and Groceries", "TRAVEL_DINING": "Travel and Dining", "ALL": "All offers"}))
        lines = alt.Chart(trend).mark_line(point=True).encode(
            x=alt.X("campaign_qtr:N", title="Campaign"), y=alt.Y("rate:Q", title="Acceptance rate", axis=alt.Axis(format="%")),
            color=alt.Color("offer:N", scale=alt.Scale(domain=["Gas and Groceries", "Travel and Dining", "All offers"], range=[TEAL, NAVY, GREY]), title=None),
            tooltip=["campaign_qtr", "offer", alt.Tooltip("rate:Q", format=".1%"), "offers", "accepts"])
        rules = alt.Chart(pd.DataFrame({"y": [0.03, 0.05], "label": ["3% breakeven", "5% threshold"]})).mark_rule(strokeDash=[4, 4]).encode(
            y="y:Q", color=alt.Color("label:N", scale=alt.Scale(domain=["3% breakeven", "5% threshold"], range=[GREY, AMBER]), legend=None))
        st.altair_chart((lines + rules).properties(height=320), use_container_width=True)
        st.caption("Dashed lines: 3% breakeven (grey) and 5% acceptance threshold (amber). Campaign-level rates sit near breakeven; the 5% threshold applies to cohorts (next tab).")
        source("gold_campaign_summary, gold_cohort_acceptance, gold_vendor_vs_bank in Unity Catalog, read with your own access.")

    # ---------------------------------------------------------- 2. Cohort explorer (EVP)
    with t2:
        a, b = st.columns([2, 1])
        offer_label = a.selectbox("Offer", list(OFFERS), key="coh_offer")
        quarter = b.selectbox("Campaign quarter", ["All", "Q1", "Q2", "Q3", "Q4"], index=2, key="coh_q")
        df = cached("cohorts", TOKEN, EMAIL, OFFERS[offer_label])
        df = df[df.offers >= 100]
        if quarter != "All":
            df = df[df.campaign_quarter == int(quarter[1])]
        keep = df.groupby("cohort_label").rate.max().sort_values(ascending=False).head(15).index
        hm = df[df.cohort_label.isin(keep)].copy()
        hm["band"] = pd.cut(hm.rate, [-1, 0.03, 0.05, 2], right=False, labels=["below 3%", "3% to 5%", "5% or more"])
        heat = alt.Chart(hm).mark_rect().encode(
            x=alt.X("campaign_qtr:N", title="Campaign"), y=alt.Y("cohort_label:N", title=None, sort=list(keep)),
            color=alt.Color("band:N", scale=alt.Scale(domain=["below 3%", "3% to 5%", "5% or more"], range=[ICE, ROSE, CRIMSON]), title="Acceptance"),
            tooltip=["cohort_label", "campaign_qtr", alt.Tooltip("rate:Q", format=".1%"), "offers", "accepts"])
        st.altair_chart(heat.properties(height=28 * max(len(keep), 4)), use_container_width=True)
        st.caption("Top 15 cohorts by best rate, cohorts with 100+ offers in a campaign. Crimson = cleared the 5% threshold; ice blue = below the 3% breakeven.")
        tbl = df.sort_values(["campaign_qtr", "rate"], ascending=[False, False]).assign(rate=lambda x: (100 * x.rate).round(1))
        st.dataframe(tbl[["campaign_qtr", "cohort_label", "offers", "accepts", "rate"]].rename(columns={
            "campaign_qtr": "Campaign", "cohort_label": "Cohort", "offers": "Offers", "accepts": "Accepts", "rate": "Rate %"}),
            hide_index=True, use_container_width=True, height=240)
        st.markdown("**Drill down by region and channel**")
        pick = st.selectbox("Cohort", list(keep), key="coh_pick") if len(keep) else None
        if pick:
            row = df[df.cohort_label == pick].iloc[0]
            geo, inc_label, cred_label = [x.strip() for x in pick.split("/")]
            inc = {"Lower Income": "LT50K", "Middle Income": "50K_100K", "Upper Middle Income": "100K_200K", "Affluent": "200K_PLUS"}[inc_label]
            cred = {"Super Prime": "SP", "Prime": "PR", "Near Prime": "NP", "Subprime": "SUB"}[cred_label]
            dd = cached("cohort_drilldown", TOKEN, EMAIL, OFFERS[offer_label], geo, inc, cred)
            if dd.empty:
                st.info("No rows visible for this cohort with your access.")
            else:
                st.dataframe(dd.assign(rate=(100 * dd.rate).round(1)).rename(columns={
                    "banking_region": "Banking region", "channel": "Channel", "offers": "Offers", "accepts": "Accepts", "rate": "Rate %"}),
                    hide_index=True, use_container_width=True)
            source("offer_detail in Unity Catalog. The region row filter applies: you see only the banking regions you are entitled to.")
        source("gold_cohort_acceptance in Unity Catalog, read with your own access.")

    # ---------------------------------------------------------- 3. Target profiles (priority list + record)
    with t3:
        tp = cached_pg("target_profiles")
        rights = ("You can approve or reject." if persona["can_approve"] else
                  "You can propose, put on hold and add notes; an executive approves." if persona["can_propose"] else "View only.")
        st.markdown(f"Next campaign **GLD-2026Q4**: {len(tp)} cohorts with 200+ eligible customers, ranked by the model's expected acceptance. {rights}")
        view = tp.assign(expected=(100 * tp.expected_rate).round(1))[[
            "reportable_rank", "cohort_label", "offer_label", "eligible_customers", "expected", "status", "owner", "due_date"]].rename(columns={
            "reportable_rank": "Rank", "cohort_label": "Cohort", "offer_label": "Offer", "eligible_customers": "Eligible",
            "expected": "Expected %", "status": "Status", "owner": "Owner", "due_date": "Due"})
        ev = st.dataframe(view, hide_index=True, use_container_width=True, height=260, on_select="rerun", selection_mode="single-row", key="tp_table")
        sel = ev.selection.rows[0] if ev.selection.rows else 0
        r = tp.iloc[sel]
        st.markdown(f"### {r.cohort_label}: {r.offer_label}")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Expected acceptance", pct(r.expected_rate), "clears 5%" if r.above_threshold else "below 5%", delta_color="normal" if r.above_threshold else "inverse")
        m2.metric("Eligible customers", f"{int(r.eligible_customers):,}")
        m3.metric("Expected cards if all offered", f"{int(round(r.eligible_customers * r.expected_rate)):,}")
        m4.metric("Status", r.status, f"due {r.due_date}" if blank(r.due_date) else "", delta_color="off")
        st.markdown(f"**Model drivers** (points = lift over an average customer): {r.top_drivers}")
        if r.ai_why:
            st.markdown(f"<div class='ai'><b>AI draft</b> ({r.ai_explanation_type}; number check {'passed' if r.ai_number_check_pass else 'did not pass, check the numbers'}):<br>"
                        f"{r.ai_why}<br><b>Suggested next action:</b> {r.ai_next_action}<br><i>{r.ai_caveat}</i></div>", unsafe_allow_html=True)
        else:
            st.caption("No AI explanation for this cohort (explanations are drafted for the top 20 only).")
        hist, changes = cached_pg("profile_evidence", r.profile_key, r.offer_variant, r.geo_type, r.income_band, r.credit_tier)
        e1, e2 = st.columns(2)
        with e1:
            st.markdown("**Evidence: this cohort in past campaigns**")
            st.dataframe(hist.assign(accept_rate=(100 * hist.accept_rate.astype(float)).round(1)).tail(8).rename(columns={
                "campaign_qtr": "Campaign", "offers": "Offers", "accepts": "Accepts", "accept_rate": "Rate %"}), hide_index=True, use_container_width=True)
        with e2:
            st.markdown("**Change history**")
            st.dataframe(changes.rename(columns={"field": "Field", "old_value": "Old", "new_value": "New", "changed_by": "By", "changed_at": "When"}),
                         hide_index=True, use_container_width=True)
        if persona["can_propose"]:
            allowed = d.STATUSES if persona["can_approve"] else ["PROPOSED", "ON_HOLD"]
            with st.form(f"edit_{r.profile_key}"):
                cur = r.status if r.status in allowed else allowed[0]
                status = st.selectbox("Status", allowed, index=allowed.index(cur))
                owner = st.text_input("Owner", value=blank(r.owner))
                notes = st.text_area("Notes", value=blank(r.notes))
                due = st.date_input("Due date", value=blank(r.due_date) or date.today())
                if st.form_submit_button("Save"):
                    try:
                        d.update_profile(persona, r.profile_key, status, owner, notes, due, EMAIL)
                        cached_pg.clear()
                        st.success("Saved to Lakebase; the change is in the history.")
                        st.rerun()
                    except PermissionError as e:
                        st.error(str(e))
        source("Lakebase: card_offer_analysis.lb_target_profile_scores (synced from ml_cohort_scores and genai_cohort_explanations) "
               "joined to app.target_profile (your decisions) and app.change_history.")

    # ---------------------------------------------------------- 4. Quarterly write-up
    with t4:
        wu = cached_pg("writeups")
        camp = st.selectbox("Campaign", list(wu.campaign_cd), key="wu_camp")
        w = wu[wu.campaign_cd == camp].iloc[0]
        st.markdown(f"<span class='badge'>Status: {w.status}</span> &nbsp; <span class='badge'>AI draft, prompt {w.prompt_version}, "
                    f"{w.model}</span> &nbsp; <span class='badge'>Number check: {'passed' if w.number_check_pass else 'did not pass'}</span>",
                    unsafe_allow_html=True)
        st.warning("These drafts did not pass the evaluation rules (evidence/05_ai_evaluation.md): an analyst must check every number before approval.")
        st.markdown(f"### {w.headline}")
        st.write(w.summary)
        c1, c2 = st.columns(2)
        c1.markdown("**Key findings**\n\n" + "\n".join(f"- {x}" for x in (w.key_findings or "").split("\n") if x))
        c2.markdown("**Next actions**\n\n" + "\n".join(f"- {x}" for x in (w.next_actions or "").split("\n") if x))
        try:
            ctw = pd.DataFrame(json.loads(w.cohorts_to_watch_json or "[]"))
            if not ctw.empty:
                st.markdown("**Cohorts to watch**")
                st.dataframe(ctw, hide_index=True, use_container_width=True)
        except ValueError:
            pass
        st.markdown("**Caveats**\n\n" + "\n".join(f"- {x}" for x in (w.caveats or "").split("\n") if x))
        if persona["can_propose"]:
            allowed = d.WRITEUP_STATUSES if persona["can_approve"] else ["DRAFT", "CHANGES_REQUESTED"]
            with st.form(f"wu_{camp}"):
                cur = w.status if w.status in allowed else allowed[0]
                status = st.selectbox("Status", allowed, index=allowed.index(cur))
                reviewer = st.text_input("Reviewer", value=blank(w.reviewer))
                edited = st.text_area("Edited summary (what will be sent)", value=blank(w.edited_text) or blank(w.summary), height=140)
                notes = st.text_area("Notes", value=blank(w.notes))
                if st.form_submit_button("Save review"):
                    try:
                        d.update_writeup(persona, camp, status, reviewer, edited, notes, EMAIL)
                        cached_pg.clear()
                        st.success("Saved to Lakebase; the change is in the history.")
                        st.rerun()
                    except PermissionError as e:
                        st.error(str(e))
        source("Lakebase: card_offer_analysis.lb_writeup_draft (synced from genai_writeup) joined to app.writeup_review.")

    # ---------------------------------------------------------- 5. Ask Genie
    with t5:
        st.caption("Answers use your own access: the row filter and masks apply.")
        samples = ["What was the overall acceptance rate in the latest campaign?",
                   "Which cohorts with at least 100 offers cleared the 5% threshold in GLD-2026Q2?",
                   "Which cohorts are expected to clear 5% in the next campaign?"]
        for col, (i, s) in zip(st.columns(len(samples)), enumerate(samples)):
            if col.button(s, key=f"sample_{i}", use_container_width=True):
                st.session_state["genie_q"] = s
        q = st.text_input("Your question", key="genie_q")
        if st.button("Ask", type="primary", use_container_width=True) and q:
            with st.spinner("Genie is working..."):
                st.session_state["genie_a"] = d.genie_ask(TOKEN, q)
        ans = st.session_state.get("genie_a")
        if ans:
            st.markdown(ans.get("text") or f"Status: {ans.get('status')}")
            if ans.get("table") is not None and not ans["table"].empty:
                st.dataframe(ans["table"], hide_index=True, use_container_width=True)
            if ans.get("sql"):
                with st.expander("SQL Genie ran"):
                    st.code(ans["sql"], language="sql")
        source("Genie space 'Gold Card Offers' over 5 governed gold tables.")
