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
ap.add_argument("--text-only", action="store_true", help="only rewrite archive/DECK_TEXT.md and the private speaker notes")
ap.add_argument("--sync-deck", default="", help="presentation ID: drop slides not in SLIDES, reorder, redraw slide 5, sync placeholder text and notes")
ap.add_argument("--old-spec", default="", help="with --sync-deck: previous build_deck.py, to detect hand edits")
ap.add_argument("--redraw-flow", default="", help="presentation ID: redraw the slide 5 architecture diagram only")
ap.add_argument("--update-notes", default="", help="presentation ID: replace its speaker notes, then rewrite the text files")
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
N = ""
SLIDES = [
    {"id": "slide01", "master": "Databricks Theme: Dark", "layout": "3 Title Slide B - Dark",
     "ph": {("CENTERED_TITLE", 0): "Arkterus Bank can Choose its Own Gold Card Targets",
            ("SUBTITLE", 1): "Gold Card Offer Analysis for the Chief Data Officer and the EVP - Data Analytics",
            ("SUBTITLE", 2): "December 2026  |  synthetic bank data, public BLS prices"},
     "notes": N + "Thank you both. When we last spoke, you told me two things: you pay a vendor for a report you can't check, and acceptance is stuck at breakeven. Today I'll show you how Arkterus can choose its own Gold card targets, from its own data, and explain every choice to the board. | Point: the title. | Next: \"Here is the answer up front.\" | If asked: synthetic data built to behave like yours; grocery prices are real BLS data."},
    {"id": "slide02", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The bank's own data finds who the vendor misses",
            ("BODY", 3): "The ask: a two-phase pilot on the next two campaigns, shadow first, then a split test",
            ("SUBTITLE", 0): "7.5% to 21.5%", ("BODY", 0): "Suburban middle-class acceptance on Gas and Groceries, Q2 2022 to Q2 2026; the vendor sends this group 7% of offers",
            ("SUBTITLE", 1): "5.89% vs 5.49%", ("BODY", 1): "The bank's model beats a dashboard baseline on its top quarter of offers (test campaigns 2026)",
            ("SUBTITLE", 2): "20,000", ("BODY", 2): "Customers on the next campaign's list, from 2 approved cohorts, none opted out"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "Here's the short version. Your best Gold card customers are suburban, middle-class households on the Gas and Groceries offer. Their acceptance has nearly tripled, from 7.5% to 21.5%, yet they get only 7% of your offers. When we tested the bank's own targeting on this year's campaigns, its best picks accepted at 5.89%, above your 5% threshold. And the list for your next campaign, 20,000 customers, is ready today. Which of these matters most to you? (PAUSE, let them answer.) | Point: the three numbers, then the ask line. | Next: \"Why this matters now.\" | If asked: 5.89% vs 5.49% for a well-built dashboard on 2026 campaigns the model never saw (+0.39 points, range +0.14 to +0.65); the list comes from 2 approved cohorts, none opted out."},
    {"id": "slide03", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "$3.8M spent at breakeven, with the signal unexplained",
            ("BODY", 1): "19 campaigns × $200,000 since Q1 2022; the latest campaign accepted at 2.5% against a 3% breakeven",
            },
     "draw": "chart",
     "visual": ["Chart: acceptance by campaign, Q1 2022 to Q3 2026; every whole campaign sits between 2.1% and 3.5%, around the 3% breakeven and under the 5% threshold; the latest is 2.5%",
                "Suburban middle class, Gas and Groceries, Q2 campaigns: 7.5% (2022), 12.3%, 16.0%, 18.5%, 21.5% (2026)",
                "$3.8M spent on the vendor since Q1 2022; the suburban signal nobody can explain; +8% new Gold cards the board wants by year 3",
                "FCRA: firm offers, criteria kept 3 years; food, grocery and restaurant spend is 20%+ of US card volume (CFPB, 2024)"],
     "notes": N + "Since Q1 2022 you have run 19 campaigns at $200,000 each, $3.8 million in total. Look at the bars: every campaign has landed around your 3% breakeven, and the latest came in at 2.5%. Now look at the red dots: one group, suburban middle-class households on the Gas and Groceries offer, has climbed every year, from 7.5% to 21.5%. That is your best signal, and today nobody can explain it or target it. At the same time, the board wants 8% more Gold cards, and you have to keep and defend your selection criteria for examiners. Every quarter you wait is another $200,000 at breakeven. | Point: the bars on the breakeven line, then the red dots climbing, then the three tiles. | Next: \"So what changes?\" | If asked: 3% breakeven is $200K / 600 cards; campaigns ranged 2.1% to 3.5%; FCRA keeps criteria 3 years."},
    {"id": "slide04", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "From the vendor's black box to a bank-owned process",
            ("BODY", 2): "Same customers, same offers: what changes is who decides and what can be shown",
            },
     "draw": "shift",
     "rows": [("Targeting", "A vendor model the bank cannot see", "The bank scores its own customers; analysts approve"),
              ("Insight", "One dimension at a time: city, income or age", "Region × income × credit × offer, with drill-down"),
              ("Speed", "Weeks of write-ups after each report", "Dashboards, Genie and a drafted write-up on day one"),
              ("Governance", "Data leaves by SFTP; no lineage", "Governed in Unity Catalog; every list traceable")],
     "notes": N + "Nothing changes for your customers or your offers, and the vendor still sends them. What changes is who decides who gets them. Today the vendor decides, and you can't see how. Tomorrow your team decides, using your own data, with a view across region, income and credit at once, and a record of every choice. | Point: each row, today then tomorrow. | Next: \"Here is how it works.\" | If asked: no change to offer fulfilment."},
    {"id": "slide05", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "Six sources in; only two decisions need a person",
            ("BODY", 1): "One serverless quarterly job runs every step; people approve the targets and the write-up"},
     "draw": "flow",
     "notes": N + "Here's how it works, in one picture. Your data comes in every quarter and runs through one automated process on one secure platform. Everyone sees only what they're allowed to see, in every tool. People make just two decisions: which customers to target, and whether the quarterly write-up is ready. We also set the pass marks before we saw any results, and where something didn't pass, we say so. The AI drafts haven't passed yet, so a person approves every one. | Point: sources on the left, through the Unity Catalog box, the App card on the right, then the Tested line. | Next: \"Here is what it means for each of you.\" | If asked: 22 quality rules; 149 files reconciled, 1 planted break caught; strain AUC gain 0.0069 vs 0.01 rule; grocery prices -0.57; deployed from one bundle."},
    {"id": "slide07", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "Each leader gets their own KPIs moved",
            ("BODY", 2): "Numbers from the test campaigns and the next campaign's forecast",
            },
     "draw": "kpis",
     "panels": [("CHIEF DATA OFFICER", [("5.89%", "Top quarter of offers accepted, against the 5% threshold"),
                                         ("9 of 106", "Cohorts expected at or above 5% next campaign (forecast)"),
                                         ("2,511", "Board target: cards by year 3 (2,325 in 2025)")]),
                ("EVP - DATA ANALYTICS", [("106", "Reportable cohorts analysed in-house"),
                                           ("10 of 10", "Genie benchmark questions answered correctly"),
                                           ("Day one", "Write-ups drafted when files land, reviewed by analysts")])],
     "notes": N + "Here's what this means for each of you. For the CDO: the bank's best picks clear your 5% threshold, 9 customer groups are expected to clear it next campaign, and there's a clear path to the board's target. For the EVP: your team can analyse every group in-house, get plain-English answers in seconds, and start each quarter with a drafted write-up instead of a blank page. Which of these do you report upward first? | Point: CDO column, then EVP. | Next: \"What is it worth?\" | If asked: 9 of 106 is a forecast; Genie 10 of 10 benchmarks."},
    {"id": "slide08", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The value case, with every assumption shown",
            ("BODY", 3): "Illustrative values, not results; the bank's own numbers match the vendor's within 0.04 points",
            ("SUBTITLE", 0): "$533K a year", ("BODY", 0): "Acceptance from 3% to 5% on 20,000 offers: +400 cards a campaign. Assumes $333 a card ($200K / 600 at breakeven), 4 campaigns",
            ("SUBTITLE", 1): "$120K a year", ("BODY", 1): "Analyst time once drafts pass review. Assumes 5 analysts, up to 3 weeks a quarter, two thirds less, $3,000 a week",
            ("SUBTITLE", 2): "2,511 cards", ("BODY", 2): "Board target by year 3 (+8% on 2,325 in 2025); 5% on 80,000 offers would give 4,000"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "What is it worth? If acceptance moves from 3% to 5% on the same 20,000 offers, that's about 1,600 more cards a year, roughly $533,000, valued at your own breakeven. Freeing up analyst time adds about $120,000 once the AI drafts are good enough. We're not counting any savings on the vendor fee. These are estimates, so let me show you the app working, and then how we would prove these numbers with your data. | Point: each card's assumption line. | Next: \"Let me show you.\" | If asked: $333 a card; 4 campaigns a year; illustrative, not a result."},
    {"id": "slide06", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "What you'll see: four stops in the app",
            ("BODY", 1): "Four stops in the live app, about seven minutes"},
     "draw": "stops",
     "cards": [("Campaign results", "Where the bank stands today"),
               ("Cohort explorer", "Which groups clear 5%, and who sees what"),
               ("Target profiles", "How the bank picks and approves its targets"),
               ("Ask Genie", "Plain-English questions, answered in seconds")],
     "notes": N + "Let me show you how this works in the app, in four stops. First, campaign results: where the bank stands today. Second, the cohort explorer: which customer groups clear 5%, and how each person sees only their region. Third, target profiles: how the bank picks and approves its next targets. And fourth, Genie: plain-English questions, answered in seconds. | Point: each card as you name it. | Next: open the app. | If asked: the demo uses the live app on synthetic data; after stop 4, come back to the last slide to close."},
    {"id": "slide11", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The ask: approve a bounded pilot on real offers",
            ("BODY", 3): "Success: the bank half at or above 5% and above the vendor half (CI above 0), with no fair-lending flag",
            ("SUBTITLE", 0): "Phase 1: Shadow", ("BODY", 0): "Score the next campaign next to the vendor's list; no change to who gets offers",
            ("SUBTITLE", 1): "Phase 2: Split Test", ("BODY", 1): "The following campaign: half the offers from bank-approved cohorts, half from the vendor",
            ("SUBTITLE", 2): "The Ask", ("BODY", 2): "Approve phase 1; kickoff Monday, January 4, with a campaign owner and a fair-lending reviewer"},
     "size": {"SUBTITLE": 22, "BODY": 17},
     "notes": N + "So that's what it looks like in practice. The next step is to prove it on your real campaigns, with very little risk. First, we score your next campaign alongside the vendor's list, without changing who gets offers. Then we split one campaign, half the bank's picks and half the vendor's, so the comparison is fair. We agree today on what success looks like. So my ask: will you approve phase one? I'd like a 30-minute kickoff on Monday, January 4, with your campaign operations lead and a fair-lending reviewer. (Stop talking and wait for their answer.) | Point: the success line, then The ask. | Next: their answer, then questions. | If asked: two quarters; masked real feeds; success means the bank's half at or above 5% and beating the vendor's half, with no fair-lending flag."},
]


def write_text_files():
    """Slide text for the repository (under 9,000 characters); speaker notes go to a private file outside the repo."""
    t = ["# Deck: slide text", "", "Plain-text copy of `deck/deck.pdf`, generated by `tools/build_deck.py`.", ""]
    n = ["# Deck: speaker notes", "", "Speaker notes for `deck/deck.pdf` (also in the Google Slides file).", ""]
    for i, sp in enumerate(SLIDES, 1):
        title = sp["ph"].get(("TITLE", 0)) or sp["ph"].get(("CENTERED_TITLE", 0))
        t.append(f"## {i}. {title}")
        for k, v in sp["ph"].items():
            if k not in (("TITLE", 0), ("CENTERED_TITLE", 0)):
                t.append("- " + v.replace("\n", "; "))
        for h, b in sp.get("cards", []) + sp.get("bands", []):
            t.append(f"- {h}: {b}")
        for h, today, tomorrow in sp.get("rows", []):
            t.append(f"- {h}: today, {today}; tomorrow, {tomorrow}")
        for head, tiles in sp.get("panels", []):
            t.append(f"- {head}: " + "; ".join(f"{n} {lab}" for n, lab in tiles))
        for v in sp.get("visual", []):
            t.append("- " + v)
        if sp.get("draw") == "flow":
            t.append("- Diagram: inside the Unity Catalog and governance layer, Lakeflow (22 quality rules; 149 files reconciled), the gold layer (cohort metrics, one 12-task job), Model + AI (reason codes per offer; every AI draft approved by a person) and Lakebase (cohort scores only; approvals and history); 6 sources (5 bank systems + BLS prices) on the left; Genie space and the Databricks App on the right, where a person approves the targets and the write-up; 4 personas: row filters, masks, lineage raw file to target list; Tested: rules written before results; 2 claims reported as not met; no age group below 0.8")
        t.append("")
        n += [f"**{i}. {title}**", sp["notes"], ""]
    open("archive/DECK_TEXT.md", "w").write("\n".join(t))
    notes_dir = os.path.expanduser("~/febar_private")
    os.makedirs(notes_dir, exist_ok=True)
    open(os.path.join(notes_dir, "SPEAKER_NOTES.md"), "w").write("\n".join(n))


def box(sid, oid, x, y, w, h, text, fill, color, size=15, bold_first=True, outline=None, align="CENTER", shape="ROUND_RECTANGLE"):
    out = [{"createShape": {"objectId": oid, "shapeType": shape, "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": w * PT, "unit": "EMU"}, "height": {"magnitude": h * PT, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill.solidFill.color,outline,contentAlignment",
                                   "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
                                                       "contentAlignment": "MIDDLE",
                                                       "outline": {"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(outline or fill)}}},
                                                                   "weight": {"magnitude": 2 if outline else 1, "unit": "PT"}}}}},
        {"insertText": {"objectId": oid, "text": text or " "}},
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


OAT, OAT_MID, LAVA, GREEN, AMBER, BLUE = "#F9F7F4", "#EEEDE9", "#FF3621", "#00A972", "#FFAB00", "#2272B4"


def pill(sid, oid, cx, y, w, text, fill, color):
    out = box(sid, oid, cx - w / 2, y - 11, w, 22, text, fill, color, 11, bold_first=False)
    out.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
    return out


def card(sid, oid, x, y, w, h, label, lab_fill, lab_color, text, fill=WHITE, color=NAVY, outline=None, accent_last=None):
    out = box(sid, oid, x, y, w, h, text, fill, color, 15, outline=outline or OAT_MID)
    if accent_last:
        start = text.rindex("\n") + 1
        out.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": start, "endIndex": len(text)},
                                        "style": {"foregroundColor": {"opaqueColor": {"rgbColor": rgb(accent_last)}}}, "fields": "foregroundColor"}})
    return out + pill(sid, oid + "_lab", x + w / 2, y, min(w - 20, 120), label, lab_fill, lab_color)


def arch(sid):
    """Slide 5: one Unity Catalog container, labelled cards inside, sources left, consumers right."""
    k = f"{sid}_k"
    r = box(sid, k + "box", 150, 135, 585, 360, "", OAT, NAVY, outline=OAT_MID)
    r += box(sid, k + "uc", 165, 150, 555, 30, "UNITY CATALOG AND GOVERNANCE LAYER", NAVY, WHITE, 15, bold_first=False)
    r.append({"updateTextStyle": {"objectId": k + "uc", "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
    r += box(sid, k + "gov", 165, 450, 555, 32, "4 personas: row filters, masks, lineage raw file to target list", OAT_MID, NAVY, 15, bold_first=False)
    r += card(sid, k + "src", 20, 250, 115, 150, "SOURCES", OAT_MID, NAVY, "6 sources\n5 bank systems + BLS prices")
    r += card(sid, k + "lf", 165, 255, 130, 130, "INGESTION", LAVA, WHITE, "Lakeflow\n22 quality rules; 149 files reconciled", outline=LAVA)
    r += card(sid, k + "gold", 310, 225, 130, 190, "GOLD", AMBER, NAVY, "Gold layer\nCohort metrics\nOne 12-task job",
              fill=NAVY, color=WHITE, outline=NAVY, accent_last=AMBER)
    r += card(sid, k + "ml", 455, 200, 265, 100, "ML AND GENAI", GREEN, WHITE, "Model + AI\nReason codes per offer; every AI draft approved by a person", outline=GREEN)
    r += card(sid, k + "lb", 455, 335, 265, 100, "SERVING", BLUE, WHITE, "Lakebase\nCohort scores only; approvals and history", outline=BLUE)
    r += card(sid, k + "gn", 750, 190, 190, 120, "SELF-SERVICE", AMBER, NAVY, "Genie space\nPlain-English answers, same access rules")
    r += card(sid, k + "app", 750, 335, 190, 140, "DECISIONS", LAVA, WHITE, "Databricks App\nA person approves the targets and the write-up", outline=LAVA)
    t = "Tested: rules written before results; 2 claims reported as not met; no age group below 0.8"
    r += box(sid, k + "test", 150, 501, 790, 28, t, WHITE, NAVY, 15, bold_first=False, outline=WHITE)
    r.append({"updateTextStyle": {"objectId": k + "test", "textRange": {"type": "FIXED_RANGE", "startIndex": 0, "endIndex": 7},
                                  "style": {"bold": True, "foregroundColor": {"opaqueColor": {"rgbColor": rgb(LAVA)}}}, "fields": "bold,foregroundColor"}})
    for i, (x1, y, x2) in enumerate([(135, 325, 165), (295, 320, 310), (440, 250, 455), (440, 385, 455), (720, 250, 750), (720, 400, 750)]):
        r += arrow(sid, f"{k}ar{i}", x1, y, x2)
    return r


def ph_size(sp, typ, idx):
    lay = sp["layout"]
    subtitle_line = typ == "BODY" and ((lay.startswith("7 ") and idx == 1) or (lay.startswith("9 ") and idx == 2) or idx == 3)
    if typ == "CENTERED_TITLE":
        size = 40
    elif typ == "TITLE":
        size = None if "Power Statement" in lay else 28
    elif lay.startswith("3 Title Slide"):
        size = 20 if idx == 1 else 15
    elif subtitle_line:
        size = 16
    else:
        size = sp.get("size", {}).get(typ, 16)
    return None if size is None else max(size, 15)


def sync_deck(pid, old_slides):
    pres = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}")
    want = [sp["id"] for sp in SLIDES]
    drop = [sl["objectId"] for sl in pres["slides"] if sl["objectId"] not in want]
    if drop:
        batch(pid, [{"deleteObject": {"objectId": o}} for o in drop])
    batch(pid, [{"updateSlidesPosition": {"slideObjectIds": [sid], "insertionIndex": i}} for i, sid in enumerate(want)])
    pres = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}")
    old = {sp["id"]: sp for sp in old_slides}
    reqs, changed, skipped = [], [], []
    for sl in pres["slides"]:
        sp = next(x for x in SLIDES if x["id"] == sl["objectId"])
        for el in sl.get("pageElements", []):
            ph = el.get("shape", {}).get("placeholder")
            if not ph:
                continue
            key = (ph["type"], ph.get("index", 0))
            new = sp["ph"].get(key)
            if new is None and sp.get("draw") and ph["type"] in ("BODY", "SUBTITLE"):
                reqs.append({"deleteObject": {"objectId": el["objectId"]}})
                changed.append(f"{sp['id']} {key} removed")
                continue
            live = "".join(t.get("textRun", {}).get("content", "") for t in el["shape"].get("text", {}).get("textElements", [])).rstrip("\n")
            if new is None or live == new:
                continue
            was = old.get(sp["id"], {}).get("ph", {}).get(key)
            if was is not None and live != was:
                skipped.append(f"{sp['id']} {key}: edited by hand")
                continue
            reqs += [{"deleteText": {"objectId": el["objectId"], "textRange": {"type": "ALL"}}},
                     {"insertText": {"objectId": el["objectId"], "text": new}}]
            size = ph_size(sp, *key)
            if size:
                reqs.append({"updateTextStyle": {"objectId": el["objectId"], "textRange": {"type": "ALL"},
                                                 "style": {"fontSize": {"magnitude": size, "unit": "PT"}}, "fields": "fontSize"}})
            changed.append(f"{sp['id']} {key}")
    if reqs:
        batch(pid, reqs)
    for sp in SLIDES:
        if not sp.get("draw"):
            continue
        sl = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}/pages/{sp['id']}")
        olds = [e["objectId"] for e in sl.get("pageElements", []) if not e.get("shape", {}).get("placeholder")]
        batch(pid, [{"deleteObject": {"objectId": o}} for o in olds] + DRAW[sp["draw"]](sp["id"]))
    return {"dropped": drop, "order": want, "text_changed": changed, "skipped_hand_edits": skipped}


def label(sid, oid, x, y, w, h, text, size, color, bold=False, align="START"):
    return [{"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": w * PT, "unit": "EMU"}, "height": {"magnitude": h * PT, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"insertText": {"objectId": oid, "text": text}},
        {"updateTextStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": {
            "fontSize": {"magnitude": size, "unit": "PT"}, "bold": bold, "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
            "fields": "fontSize,bold,foregroundColor"}},
        {"updateParagraphStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": {"alignment": align}, "fields": "alignment"}}]


def hline(sid, oid, x1, x2, y, color, dash="DASH", weight=1.5):
    return [{"createLine": {"objectId": oid, "lineCategory": "STRAIGHT", "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": (x2 - x1) * PT, "unit": "EMU"}, "height": {"magnitude": 1, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x1 * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"updateLineProperties": {"objectId": oid, "fields": "dashStyle,lineFill,weight", "lineProperties": {
            "dashStyle": dash, "weight": {"magnitude": weight, "unit": "PT"}, "lineFill": {"solidFill": {"color": {"rgbColor": rgb(color)}}}}}}]


def rect(sid, oid, x, y, w, h, fill, shape="RECTANGLE"):
    return [{"createShape": {"objectId": oid, "shapeType": shape, "elementProperties": {
        "pageObjectId": sid, "size": {"width": {"magnitude": w * PT, "unit": "EMU"}, "height": {"magnitude": h * PT, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": x * PT, "translateY": y * PT, "unit": "EMU"}}}},
        {"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill.solidFill.color,outline", "shapeProperties": {
            "shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
            "outline": {"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}}, "weight": {"magnitude": 0.5, "unit": "PT"}}}}}]


def stat(sid, oid, x, y, w, h, big, small, big_color, fill=LIGHT, big_size=28):
    text = f"{big}\n{small}"
    out = box(sid, oid, x, y, w, h, text, fill, NAVY, 15, bold_first=False, align="START")
    out.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": 0, "endIndex": len(big)},
                                    "style": {"fontSize": {"magnitude": big_size, "unit": "PT"}, "bold": True,
                                              "foregroundColor": {"opaqueColor": {"rgbColor": rgb(big_color)}}},
                                    "fields": "fontSize,bold,foregroundColor"}})
    return out


# Whole-campaign acceptance (gold_campaign_summary, 2026-12-16) and the suburban Q2 path (answer key F3, evidence/HEADLINES.md)
CAMPAIGN_RATES = [2.90, 3.24, 2.14, 2.15, 3.03, 3.21, 2.24, 2.29, 3.06, 3.40, 2.55, 2.44, 3.24, 3.54, 2.42, 2.43, 3.43, 3.51, 2.47]
SUBURBAN_Q2 = [7.5, 12.3, 16.0, 18.5, 21.5]


def chart(sid):
    k = f"{sid}_g"
    x0, x1, base, per = 70, 600, 468, 11.5          # 1 point of acceptance = 11.5pt
    slot = (x1 - x0) / len(CAMPAIGN_RATES)
    r = box(sid, k + "frame", x0 - 18, 124, x1 - x0 + 36, 372, "", WHITE, NAVY, bold_first=False, outline="#D0D4D6", shape="RECTANGLE")  # border around the whole chart
    r += label(sid, k + "ttl", x0, 132, 530, 24, "Acceptance by campaign, Q1 2022 to Q3 2026", 15, NAVY, bold=True)
    leg = "■ Whole campaign     ● Suburban middle class, Gas and Groceries (Q2)"
    r += label(sid, k + "leg", x0, 154, 530, 22, leg, 13, NAVY)
    j = leg.index("●")
    r += [{"updateTextStyle": {"objectId": k + "leg", "textRange": {"type": "FIXED_RANGE", "startIndex": 0, "endIndex": 1},
                               "style": {"foregroundColor": {"opaqueColor": {"rgbColor": rgb(TEAL)}}}, "fields": "foregroundColor"}},
          {"updateTextStyle": {"objectId": k + "leg", "textRange": {"type": "FIXED_RANGE", "startIndex": j, "endIndex": j + 1},
                               "style": {"foregroundColor": {"opaqueColor": {"rgbColor": rgb(LAVA)}}}, "fields": "foregroundColor"}}]
    for i, v in enumerate(CAMPAIGN_RATES):
        h = v * per
        r += rect(sid, f"{k}b{i}", x0 + i * slot + 5, base - h, slot - 10, h, LAVA if i == len(CAMPAIGN_RATES) - 1 else TEAL)
    r += label(sid, k + "last", x1 - slot / 2 - 24, base - 5 * per + 1, 48, 20, "2.5%", 13, LAVA, bold=True, align="CENTER")
    r += hline(sid, k + "axis", x0, x1, base, MUTED, dash="SOLID", weight=1)
    r += hline(sid, k + "be", x0, x1, base - 3 * per, MUTED)
    r += hline(sid, k + "th", x0, x1, base - 5 * per, AMBER)
    r += label(sid, k + "bel", x0 + 2 * slot, base - 5 * per + 1, 110, 18, "3% breakeven", 12, MUTED)
    r += label(sid, k + "thl", x0 + 2 * slot, base - 5 * per - 27, 110, 18, "5% threshold", 12, AMBER, bold=True)
    for n, v in enumerate(SUBURBAN_Q2):
        cx, cy = x0 + (1 + 4 * n) * slot + slot / 2, base - v * per
        r += rect(sid, f"{k}d{n}", cx - 7, cy - 7, 14, 14, LAVA, shape="ELLIPSE")
        r += label(sid, f"{k}dl{n}", cx - 30, cy - 30, 60, 20, f"{v}%", 13, LAVA, bold=True, align="CENTER")
    for n, yr in enumerate(range(2022, 2027)):
        span = min(4, len(CAMPAIGN_RATES) - 4 * n)
        r += label(sid, f"{k}yr{n}", x0 + 4 * n * slot, base + 3, span * slot, 20, str(yr), 13, NAVY, align="CENTER")
    for n, (big, small, col) in enumerate([("$3.8M", "spent on the vendor since Q1 2022", LAVA),
                                            ("7.5% to 21.5%", "a suburban signal nobody can explain", TEAL),
                                            ("+8%", "new Gold cards the board wants by year 3", NAVY)]):
        r += stat(sid, f"{k}s{n}", 630, 124 + n * 128, 270, 116, big, small, col)
    r += label(sid, k + "foot", x0 - 18, 502, 830, 22, "FCRA: firm offers, criteria kept 3 years   |   Food, grocery and restaurant spend: 20%+ of US card volume (CFPB, 2024)", 13, MUTED)
    return r


def shift(sid):
    k = f"{sid}_s"
    sp = next(x for x in SLIDES if x["id"] == sid)
    r = box(sid, k + "ht", 200, 140, 270, 28, "TODAY: THE VENDOR DECIDES", MUTED, WHITE, 13, bold_first=False)
    r += box(sid, k + "hm", 515, 140, 385, 28, "TOMORROW: THE BANK DECIDES", GREEN, WHITE, 13, bold_first=False)
    for oid in (k + "ht", k + "hm"):
        r.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
    for i, (h, today, tomorrow) in enumerate(sp["rows"]):
        y = 180 + i * 76
        r += box(sid, f"{k}l{i}", 60, y, 125, 66, h, NAVY, WHITE, 15, bold_first=False)
        r.append({"updateTextStyle": {"objectId": f"{k}l{i}", "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
        r += box(sid, f"{k}t{i}", 200, y, 270, 66, today, OAT_MID, NAVY, 15, bold_first=False)
        r += arrow(sid, f"{k}a{i}", 476, y + 33, 510)
        r += box(sid, f"{k}m{i}", 515, y, 385, 66, tomorrow, WHITE, NAVY, 15, bold_first=False, outline=GREEN)
    return r


def kpis(sid):
    k = f"{sid}_p"
    sp = next(x for x in SLIDES if x["id"] == sid)
    for n, (head, tiles) in enumerate(sp["panels"]):
        x, col = 60 + n * 430, (NAVY, GREEN)[n]
        r = [] if n == 0 else r
        r += box(sid, f"{k}h{n}", x, 140, 410, 36, head, col, WHITE, 15, bold_first=False)
        r.append({"updateTextStyle": {"objectId": f"{k}h{n}", "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
        for i, (big, small) in enumerate(tiles):
            r += stat(sid, f"{k}t{n}{i}", x, 190 + i * 100, 410, 90, big, small, (TEAL, GREEN)[n] if i else (LAVA, GREEN)[n])
    return r


def stops(sid):
    k = f"{sid}_d"
    sp = next(x for x in SLIDES if x["id"] == sid)
    r, w, g = [], 195, 20
    for i, (h, b) in enumerate(sp["cards"]):
        x = 60 + i * (w + g)
        text = f"{h}\n{b}"
        r += box(sid, f"{k}c{i}", x, 175, w, 250, text, LIGHT, NAVY, 16, outline=OAT_MID)
        r.append({"updateTextStyle": {"objectId": f"{k}c{i}", "textRange": {"type": "FIXED_RANGE", "startIndex": 0, "endIndex": len(h)},
                                      "style": {"fontSize": {"magnitude": 19, "unit": "PT"}}, "fields": "fontSize"}})
        r += box(sid, f"{k}n{i}", x + w / 2 - 26, 150, 52, 52, str(i + 1), (LAVA, TEAL, GREEN, NAVY)[i], WHITE, 22, bold_first=False, shape="ELLIPSE")
        r.append({"updateTextStyle": {"objectId": f"{k}n{i}", "textRange": {"type": "ALL"}, "style": {"bold": True}, "fields": "bold"}})
        if i < len(sp["cards"]) - 1:
            r += arrow(sid, f"{k}a{i}", x + w + 2, 300, x + w + g - 2)
    return r


DRAW = {"stops": stops, "flow": arch, "chart": chart, "shift": shift, "kpis": kpis}


if a.text_only:
    write_text_files()
    raise SystemExit(0)

if a.update_notes:
    pres = call("GET", f"https://slides.googleapis.com/v1/presentations/{a.update_notes}")
    reqs = []
    for sl in pres["slides"]:
        sp = next(x for x in SLIDES if x["id"] == sl["objectId"])
        nid = sl["slideProperties"]["notesPage"]["notesProperties"]["speakerNotesObjectId"]
        shape = next((e for e in sl["slideProperties"]["notesPage"].get("pageElements", []) if e["objectId"] == nid), {})
        if shape.get("shape", {}).get("text"):
            reqs.append({"deleteText": {"objectId": nid, "textRange": {"type": "ALL"}}})
        reqs.append({"insertText": {"objectId": nid, "text": sp["notes"]}})
    batch(a.update_notes, reqs)
    write_text_files()
    print(json.dumps({"notes_updated": len(pres["slides"])}))
    raise SystemExit(0)

if a.sync_deck:

    old_slides = []
    if a.old_spec:
        src = open(a.old_spec).read()
        old_slides = eval(compile(src[src.index("SLIDES = ["):src.index("\n]\n", src.index("SLIDES = ["))+2].split("=", 1)[1].strip(), "old", "eval"), {"N": N})
    out = sync_deck(a.sync_deck, old_slides)
    write_text_files()
    print(json.dumps(out))
    raise SystemExit(0)

if a.redraw_flow:
    sl = call("GET", f"https://slides.googleapis.com/v1/presentations/{a.redraw_flow}/pages/slide05")
    old = [e["objectId"] for e in sl.get("pageElements", []) if not e.get("shape", {}).get("placeholder")]
    batch(a.redraw_flow, [{"deleteObject": {"objectId": o}} for o in old] + arch("slide05"))
    write_text_files()
    print(json.dumps({"deleted": len(old), "redrawn": "slide05"}))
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



for sp in SLIDES:
    sid = sp["id"]
    if sp.get("draw"):
        reqs += DRAW[sp["draw"]](sid)
    if sp.get("cards") and not sp.get("draw"):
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
