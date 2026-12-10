"""Build the business deck on the Databricks corporate template (Google Slides API).

Rules followed: only the template's layouts, fonts and colours; every new slide is inserted directly
after an existing slide on the same master, then moved into place; text sits inside its own shape;
unused placeholders are deleted; body text 15 pt or larger; speaker notes on every slide.
Every number comes from evidence/HEADLINES.md.

Usage: GOOGLE_ACCESS_TOKEN=... python tools/build_deck.py --template <id> [--pres <id to rebuild>]
Prints the presentation ID. Writes deck/DECK_NOTES.md (slide text and notes as plain text).
"""

import argparse
import json
import os
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--template", required=True)
ap.add_argument("--title", default="Gold Card Offer Analysis - Arkterus Bank")
ap.add_argument("--text-only", action="store_true", help="only rewrite deck/DECK_TEXT.md and deck/SPEAKER_NOTES.md")
a = ap.parse_args()
TOK = os.environ.get("GOOGLE_ACCESS_TOKEN", "")
QP = "gcp-dev-field-eng-aiapiquota"
NAVY, TEAL, MUTED, LIGHT, RED, WHITE = "#1B3037", "#1B5161", "#618793", "#F1F1F1", "#FF3620", "#FFFFFF"
PT = 12700


def call(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {TOK}", "x-goog-user-project": QP,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url.split('?')[0]} -> {e.code}: {e.read().decode()[:800]}")


def batch(pid, reqs):
    for i in range(0, len(reqs), 60):
        call("POST", f"https://slides.googleapis.com/v1/presentations/{pid}:batchUpdate", {"requests": reqs[i:i + 60]})


def rgb(h):
    h = h.lstrip("#")
    return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}


# ------------------------------------------------------------------ content (numbers: evidence/HEADLINES.md)
N = "[YOUR WORDS] "
SLIDES = [
    {"id": "slide01", "master": "Databricks Theme: Dark", "layout": "3 Title Slide B - Dark",
     "ph": {("CENTERED_TITLE", 0): "Arkterus Bank can choose its own Gold card targets",
            ("SUBTITLE", 1): "Gold Card Offer Analysis for the Chief Data Officer and the EVP - Data Analytics",
            ("SUBTITLE", 2): "December 2026  |  synthetic bank data, public BLS prices"},
     "notes": N + "Purpose: set the change in one line. Talk track: today the vendor picks who gets a Gold card offer; this shows the bank can pick its own targets from its own data, and prove it. Evidence: all bank data is synthetic; grocery prices are public BLS data. Transition: here is the answer up front. Likely question: is this real data? No, synthetic, built to behave like the bank's."},
    {"id": "slide02", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The bank's own data finds who the vendor misses",
            ("BODY", 3): "The ask: a two-phase pilot on the next two campaigns, shadow first, then a split test",
            ("SUBTITLE", 0): "7.5% to 21.5%", ("BODY", 0): "Suburban middle-class acceptance on Gas and Groceries, Q2 2022 to Q2 2026; the vendor sends this group 7% of offers",
            ("SUBTITLE", 1): "5.89% vs 5.49%", ("BODY", 1): "The bank's model beats a dashboard baseline on its top quarter of offers (test campaigns 2026)",
            ("SUBTITLE", 2): "20,000", ("BODY", 2): "Customers on the next campaign's list, from 2 approved cohorts, none opted out"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "Purpose: the answer before the detail. Talk track: three numbers. The bank's best responders are suburban middle-class households on Gas and Groceries, up from 7.5% to 21.5%, yet they get 7% of offers. The bank's own model ranks offers better than a good dashboard (5.89% vs 5.49%, CI +0.14 to +0.65 points). And the next campaign's 20,000-customer list is ready from cohorts the bank approved. Evidence: 00, 05, 09. Transition: why this matters now. Likely question: why not just ask the vendor to change? Because the bank cannot see or check the vendor's logic."},
    {"id": "slide03", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "$3.8M spent at breakeven, with the signal unexplained",
            ("BODY", 1): "19 campaigns × $200,000 since Q1 2022; the latest campaign accepted at 2.5% against a 3% breakeven",
            ("BODY", 0): "Suburban middle-class Gas and Groceries acceptance rose from 7.5% to 21.5%, but nobody can say why\nThe board wants +8% new Gold cards by year 3\nPrescreened offers are firm offers, and the selection criteria must be kept for 3 years (FCRA)\nFood, grocery and restaurant spend is over 20% of US card volume (CFPB, 2024)"},
     "size": {"BODY": 18},
     "notes": N + "Purpose: one number for the pain and the reasons to act now. Talk track: $3.8M over 19 campaigns at roughly breakeven; the latest campaign was 2.5%. The bank's strongest signal is unexplained, the board wants growth, and examiners expect explainable selection criteria. Evidence: USE_CASE.md sections 2 and 3, sources S3 and S4. Transition: what changes. Likely question: is 3% really breakeven? It is the bank's own figure: $200K per 20,000 offers is about $333 a card."},
    {"id": "slide04", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "From the vendor's black box to a bank-owned process",
            ("BODY", 2): "Same customers, same offers: what changes is who decides and what can be shown",
            ("SUBTITLE", 0): "Today: the vendor decides",
            ("BODY", 0): "Targets come from a model the bank cannot see\nOne dimension at a time: city, or income, or age\nWeeks of write-ups after each report\nData leaves by SFTP; no lineage",
            ("SUBTITLE", 1): "Tomorrow: the bank decides",
            ("BODY", 1): "The bank scores its own customers; analysts approve\nCohorts by region, income, credit and offer\nDashboards, Genie and a drafted write-up on day one\nGoverned in Unity Catalog; every list traceable"},
     "size": {"SUBTITLE": 20, "BODY": 17},
     "notes": N + "Purpose: before and after in four rows. Talk track: targeting, insight depth, time to insight, trust. Evidence: USE_CASE.md section 5. Transition: how it works as one flow. Likely question: does the vendor go away? No, it still sends the offers; the bank decides who gets them."},
    {"id": "slide05", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "Six sources in; only two decisions need a person",
            ("BODY", 1): "One quarterly job runs every step; people approve the targets and the write-up"},
     "flow": True,
     "notes": N + "Purpose: the whole system in one picture. Talk track: quarterly files land; the pipeline checks them with 22 rules, quarantines bad rows and reconciles every file; Unity Catalog governs the gold tables; the model scores customers and GenAI drafts the write-up; Lakebase holds decisions. A person approves target profiles and the write-up; everything else is one 12-task job. Evidence: 01, 09. Transition: what you are about to see. Likely question: what happens when a file is wrong? The rows go to quarantine with a reason, and a reconciliation break shows up (1 planted break was caught)."},
    {"id": "slide06", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "What you'll see: four stops in the app",
            ("BODY", 1): "Watch for the 5% threshold, the region filter, the approval and the AI draft labels"},
     "cards": [("1  Campaign results", "Watch: the latest campaign at 2.5%, under the 3% breakeven line"),
               ("2  Cohort explorer", "Watch: suburban cells turn teal; a regional analyst sees one region"),
               ("3  Target profiles", "Watch: model drivers, the AI draft labelled, and Approve writing to the history"),
               ("4  Ask Genie", "Watch: a plain-English answer with its SQL; it declines personal data")],
     "notes": N + "Purpose: set up the demo so the audience knows what to look for. Talk track: four stops, one thing to watch at each. Evidence: 10 (12 rows for an executive vs 3 for a regional analyst), 07, 08. Transition: what each leader gets. Likely question: can I ask my own question? Yes, in Ask Genie."},
    {"id": "slide07", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "Each leader gets their own KPIs moved",
            ("BODY", 2): "Numbers from the test campaigns and the next campaign's forecast",
            ("SUBTITLE", 0): "Chief Data Officer",
            ("BODY", 0): "Acceptance vs 5%: the model's top quarter at 5.89%\n9 of 106 cohorts expected at or above 5% next campaign\nBoard target: 2,325 cards in 2025, 2,511 by year 3",
            ("SUBTITLE", 1): "EVP - Data Analytics",
            ("BODY", 1): "All 106 reportable cohorts analysed in-house\nGenie answers 10 of 10 benchmark questions\nWrite-ups drafted on file landing, reviewed by analysts"},
     "size": {"SUBTITLE": 20, "BODY": 17},
     "notes": N + "Purpose: put each leader's own KPI on the slide. Talk track: for the CDO, acceptance against the 5% threshold and the board target; for the EVP, how much the team can analyse itself and how fast. Evidence: 05, 08, HEADLINES. Transition: what it is worth. Likely question: is 9 of 106 a forecast? Yes, a model forecast for the next campaign, not a result."},
    {"id": "slide08", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The value case, with every assumption shown",
            ("BODY", 3): "Illustrative values, not results; the bank's own numbers match the vendor's within 0.04 points",
            ("SUBTITLE", 0): "$533K a year", ("BODY", 0): "Acceptance from 3% to 5% on 20,000 offers: +400 cards a campaign. Assumes $333 a card ($200K / 600 at breakeven), 4 campaigns",
            ("SUBTITLE", 1): "$120K a year", ("BODY", 1): "Analyst time once drafts pass review. Assumes 5 analysts, up to 3 weeks a quarter, two thirds less, $3,000 a week",
            ("SUBTITLE", 2): "2,511 cards", ("BODY", 2): "Board target by year 3 (+8% on 2,325 in 2025); 5% on 80,000 offers would give 4,000"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "Purpose: value with nothing hidden. Talk track: $533K comes from moving acceptance from 3% to 5% at the bank's own breakeven value per card; $120K is analyst time and only counts once the drafts pass review, which they do not yet; the board target is met with headroom at 5%. No saving is claimed on the vendor fee. Evidence: USE_CASE.md section 6, HEADLINES value case. Transition: why you can trust it. Likely question: can the bank really fill 20,000 offers at 5%? The next list's model forecast averages 9.2%, but that is a forecast, which is why we propose a pilot."},
    {"id": "slide09", "master": "Databricks Theme: Light", "layout": "11 Content C - 3 Column",
     "ph": {("TITLE", 0): "Trust it: governed, tested and honest about limits",
            ("BODY", 3): "Rules for success were written before any result",
            ("SUBTITLE", 0): "Governed", ("BODY", 0): "4 personas stored as data\nA regional analyst sees 85,998 of 300,000 customers\nNames, emails and credit scores masked unless entitled",
            ("SUBTITLE", 1): "Tested", ("BODY", 1): "Cash-flow strain and grocery prices: reported as no claim\nAI drafts failed the rules, so they stay analyst-reviewed\nNo age group below 0.8 in the fair-lending check",
            ("SUBTITLE", 2): "Traceable", ("BODY", 2): "149 files reconciled; the 1 planted break caught\nOne history row for every change\nLineage from raw file to target list"},
     "size": {"SUBTITLE": 20, "BODY": 16},
     "notes": N + "Purpose: earn trust by showing limits as well as wins. Talk track: governance applies in every tool; the tests were fixed before results, and two claims failed and are reported as failed; the GenAI drafts did not pass the rules, so a person reviews them; every file, change and list is traceable. Evidence: 06, 05, 01, 07. Transition: the platform on one page. Likely question: what failed exactly? The cash-flow strain gain was 0.0069 AUC against a 0.01 rule, and grocery prices moved opposite to acceptance."},
    {"id": "slide10", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "One platform, end to end, for the technical team",
            ("BODY", 1): "Serverless throughout; deployed from one bundle"},
     "bands": [("Ingest and process", "Lakeflow pipeline (Auto Loader, AUTO CDC, expectations) and one 12-task Lakeflow Job"),
               ("Govern", "Unity Catalog: entitlements table, region row filter, masks, tags, lineage"),
               ("Intelligence", "Logistic regression per offer in MLflow and Unity Catalog; ai_query drafts; MLflow judges"),
               ("Serve and act", "Lakebase (Postgres) for decisions, a Genie space, and a Databricks App")],
     "notes": N + "Purpose: the one-page view for the technical buyer. Talk track: four layers on one platform, deployed as code. Evidence: README how it works, BUILD_PLAN.md. Transition: how to prove it with your data. Likely question: why logistic regression? Reason codes for every customer, which fair-lending review expects."},
    {"id": "slide11", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "A bounded pilot proves it on real offers",
            ("BODY", 3): "Success: the bank half at or above 5% and above the vendor half (CI above 0), with no fair-lending flag",
            ("SUBTITLE", 0): "Phase 1: shadow", ("BODY", 0): "Score the next campaign next to the vendor's list; no change to who gets offers",
            ("SUBTITLE", 1): "Phase 2: split test", ("BODY", 1): "The following campaign: half the offers from bank-approved cohorts, half from the vendor",
            ("SUBTITLE", 2): "What we need", ("BODY", 2): "Masked real feeds, a campaign operations owner, and a fair-lending reviewer"},
     "size": {"SUBTITLE": 22, "BODY": 17},
     "notes": N + "Purpose: a low-risk next step with a clear pass mark. Talk track: phase 1 changes nothing for customers and shows the bank's scores next to the vendor's; phase 2 splits one campaign so the comparison is fair; the pass mark is written now, before the pilot. Evidence: EVAL_PROTOCOL.md approach. Transition: close. Likely question: how long? Two campaigns, so two quarters."},
    {"id": "slide12", "master": "Databricks Theme: Light", "layout": "Content E - Power Statement 1",
     "ph": {("TITLE", 0): "Next quarter's Gold card targets can come from the bank's own data"},
     "notes": N + "Purpose: close on the change and the decision. Talk track: the bank can see its best customers, choose its own targets, and prove the result; the ask is the two-phase pilot. Transition: questions. Likely question: what do you need from us this week? A campaign operations owner and a fair-lending reviewer for phase 1."},
]


def write_text_files():
    """Plain-text copies for the repository: slide text and speaker notes (two files, each under 9,000 characters)."""
    t = ["# Deck: slide text", "", "Plain-text copy of `deck/deck.pdf`, generated by `tools/build_deck.py`. Speaker notes: `SPEAKER_NOTES.md`.", ""]
    n = ["# Deck: speaker notes", "", "Speaker notes for `deck/deck.pdf` (also in the Google Slides file). Marked [YOUR WORDS]: the presenter rewrites them.", ""]
    for i, sp in enumerate(SLIDES, 1):
        title = sp["ph"].get(("TITLE", 0)) or sp["ph"].get(("CENTERED_TITLE", 0))
        t.append(f"## {i}. {title}")
        for k, v in sp["ph"].items():
            if k not in (("TITLE", 0), ("CENTERED_TITLE", 0)):
                t.append("- " + v.replace("\n", "; "))
        for h, b in sp.get("cards", []) + sp.get("bands", []):
            t.append(f"- {h}: {b}")
        if sp.get("flow"):
            t.append("- Flow: 6 sources, Lakeflow, Unity Catalog, Model + AI, Lakebase, App + Genie; a person approves the targets and the write-up")
        t.append("")
        n += [f"**{i}. {title}**", sp["notes"], ""]
    open("deck/DECK_TEXT.md", "w").write("\n".join(t))
    open("deck/SPEAKER_NOTES.md", "w").write("\n".join(n))


if a.text_only:
    write_text_files()
    raise SystemExit(0)

# ------------------------------------------------------------------ build
copy = call("POST", f"https://www.googleapis.com/drive/v3/files/{a.template}/copy?supportsAllDrives=true", {"name": a.title, "parents": ["root"]})  # own Drive, never the template's shared drive
pid = copy["id"]
pres = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}")
masters = {m["objectId"]: m["masterProperties"]["displayName"] for m in pres["masters"]}
layouts = {}
for l in pres["layouts"]:
    key = (masters.get(l["layoutProperties"]["masterObjectId"]), l["layoutProperties"]["displayName"])
    layouts.setdefault(key, l)
originals = [s["objectId"] for s in pres["slides"]]
anchor = {}
for i, s in enumerate(pres["slides"]):
    anchor.setdefault(masters.get(s["slideProperties"]["masterObjectId"]), s["objectId"])

reqs, filled = [], {}
for sp in SLIDES:
    lay = layouts[(sp["master"], sp["layout"])]
    after = [s["objectId"] for s in pres["slides"]].index(anchor[sp["master"]]) + 1
    mappings = []
    for el in lay.get("pageElements", []):
        ph = el.get("shape", {}).get("placeholder")
        if ph and ph["type"] != "SLIDE_NUMBER":
            oid = f"{sp['id']}_{ph['type'].lower()}_{ph.get('index', 0)}"
            mappings.append({"layoutPlaceholder": {"type": ph["type"], "index": ph.get("index", 0)}, "objectId": oid})
            filled[oid] = (sp, ph["type"], ph.get("index", 0))
    reqs.append({"createSlide": {"objectId": sp["id"], "insertionIndex": after,
                                 "slideLayoutReference": {"layoutId": lay["objectId"]}, "placeholderIdMappings": mappings}})
batch(pid, reqs)

reqs = []
for oid, (sp, typ, idx) in filled.items():
    text = sp["ph"].get((typ, idx))
    if text is None:
        reqs.append({"deleteObject": {"objectId": oid}})  # replace placeholders we do not use
        continue
    reqs.append({"insertText": {"objectId": oid, "text": text}})
    lay = sp["layout"]
    subtitle_line = typ == "BODY" and ((lay.startswith("7 ") and idx == 1) or (lay.startswith("9 ") and idx == 2) or idx == 3)
    if typ == "CENTERED_TITLE":
        size = 40  # three lines inside the title box, clear of the logo
    elif typ == "TITLE":
        size = None if "Power Statement" in lay else 28  # one line above the layout's subtitle line
    elif lay.startswith("3 Title Slide"):
        size = 20 if idx == 1 else 15
    elif subtitle_line:
        size = 16
    else:
        size = sp.get("size", {}).get(typ, 16)
    size = None if size is None else max(size, 15)
    if size:
        reqs.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "ALL"},
                                         "style": {"fontSize": {"magnitude": size, "unit": "PT"}}, "fields": "fontSize"}})


def box(sid, oid, x, y, w, h, text, fill, color, size=15, bold_first=True, outline=None, align="CENTER"):
    out = [{"createShape": {"objectId": oid, "shapeType": "ROUND_RECTANGLE", "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": w * PT, "unit": "EMU"}, "height": {"magnitude": h * PT, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill.solidFill.color,outline,contentAlignment",
                                   "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
                                                       "contentAlignment": "MIDDLE",
                                                       "outline": {"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(outline or fill)}}},
                                                                   "weight": {"magnitude": 2 if outline else 1, "unit": "PT"}}}}},
        {"insertText": {"objectId": oid, "text": text}},
        {"updateTextStyle": {"objectId": oid, "textRange": {"type": "ALL"},
                             "style": {"fontSize": {"magnitude": size, "unit": "PT"}, "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
                             "fields": "fontSize,foregroundColor"}},
        {"updateParagraphStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": {"alignment": align}, "fields": "alignment"}}]
    if bold_first and "\n" in text:
        out.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": 0, "endIndex": text.index("\n")},
                                        "style": {"bold": True}, "fields": "bold"}})
    return out


def arrow(sid, oid, x1, y, x2):
    return [{"createLine": {"objectId": oid, "lineCategory": "STRAIGHT", "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": (x2 - x1) * PT, "unit": "EMU"}, "height": {"magnitude": 1, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x1 * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"updateLineProperties": {"objectId": oid, "fields": "endArrow,lineFill,weight", "lineProperties": {
            "endArrow": "FILL_ARROW", "weight": {"magnitude": 2, "unit": "PT"}, "lineFill": {"solidFill": {"color": {"rgbColor": rgb(MUTED)}}}}}}]


for sp in SLIDES:
    sid = sp["id"]
    if sp.get("flow"):
        steps = ["6 sources\nlanded each quarter", "Lakeflow\n22 quality rules", "Unity Catalog\ngoverned gold",
                 "Model + AI\nscores and drafts", "Lakebase\ndecisions, history", "App + Genie\nCDO and EVP"]
        w, g, x0, y = 128, 14, 60, 190
        for i, t in enumerate(steps):
            reqs += box(sid, f"{sid}_b{i}", x0 + i * (w + g), y, w, 110, t, TEAL if i < 4 else NAVY, WHITE, 15)
            if i < len(steps) - 1:
                reqs += arrow(sid, f"{sid}_a{i}", x0 + i * (w + g) + w + 1, y + 55, x0 + (i + 1) * (w + g) - 1)
        reqs += box(sid, f"{sid}_job", x0, 335, 4 * w + 3 * g, 90, "Automated\nOne 12-task quarterly job; bad rows quarantined with a reason",
                    LIGHT, NAVY, 15)
        reqs += box(sid, f"{sid}_p1", x0 + 4 * (w + g), 335, w, 90, "A person\napproves the targets", WHITE, NAVY, 15, outline=RED)
        reqs += box(sid, f"{sid}_p2", x0 + 5 * (w + g), 335, w, 90, "A person\napproves the write-up", WHITE, NAVY, 15, outline=RED)
    if sp.get("cards"):
        for i, (h, b) in enumerate(sp["cards"]):
            x, y = 60 + (i % 2) * 430, 160 + (i // 2) * 160
            reqs += box(sid, f"{sid}_c{i}", x, y, 410, 140, f"{h}\n{b}", LIGHT, NAVY, 17, align="START")
    if sp.get("bands"):
        for i, (h, b) in enumerate(sp["bands"]):
            reqs += box(sid, f"{sid}_l{i}", 60, 150 + i * 84, 838, 72, f"{h}\n{b}", TEAL if i % 2 == 0 else NAVY, WHITE, 16, align="START")
batch(pid, reqs)

# move our slides into order at the front, then remove the template's example slides
batch(pid, [{"updateSlidesPosition": {"slideObjectIds": [sp["id"]], "insertionIndex": i}} for i, sp in enumerate(SLIDES)])
batch(pid, [{"deleteObject": {"objectId": o}} for o in originals])

# speaker notes
pres = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}")
reqs = []
for s in pres["slides"]:
    sp = next(x for x in SLIDES if x["id"] == s["objectId"])
    nid = s["slideProperties"]["notesPage"]["notesProperties"]["speakerNotesObjectId"]
    reqs.append({"insertText": {"objectId": nid, "text": sp["notes"]}})
batch(pid, reqs)

write_text_files()
print(json.dumps({"presentation_id": pid, "slides": len(pres["slides"])}))
