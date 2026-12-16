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
N = "[YOUR WORDS] "
SLIDES = [
    {"id": "slide01", "master": "Databricks Theme: Dark", "layout": "3 Title Slide B - Dark",
     "ph": {("CENTERED_TITLE", 0): "Arkterus Bank can Choose its Own Gold Card Targets",
            ("SUBTITLE", 1): "Gold Card Offer Analysis for the Chief Data Officer and the EVP - Data Analytics",
            ("SUBTITLE", 2): "December 2026  |  synthetic bank data, public BLS prices"},
     "notes": N + "Say: When we last spoke, you described a vendor report you can't check and acceptance stuck at breakeven. In the next 15 minutes I'll show that Arkterus can pick its own Gold card targets from its own data, and prove each pick to the board. | Point: the title. | Next: \"Here is the answer up front.\" | Ready: synthetic data built to behave like yours; grocery prices are real BLS data."},
    {"id": "slide02", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The bank's own data finds who the vendor misses",
            ("BODY", 3): "The ask: a two-phase pilot on the next two campaigns, shadow first, then a split test",
            ("SUBTITLE", 0): "7.5% to 21.5%", ("BODY", 0): "Suburban middle-class acceptance on Gas and Groceries, Q2 2022 to Q2 2026; the vendor sends this group 7% of offers",
            ("SUBTITLE", 1): "5.89% vs 5.49%", ("BODY", 1): "The bank's model beats a dashboard baseline on its top quarter of offers (test campaigns 2026)",
            ("SUBTITLE", 2): "20,000", ("BODY", 2): "Customers on the next campaign's list, from 2 approved cohorts, none opted out"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "Say: Here's the headline. Your best responders, suburban middle-class households on Gas and Groceries, went from 7.5% to 21.5%, yet they get only 7% of your offers. On held-out 2026 campaigns, your own model's top quarter accepted at 5.89%, against 5.49% for a good dashboard. And the next list of 20,000 is ready. Which of those matters most to you? (PAUSE, let them answer.) | Point: the three numbers, then the ask line. | Next: \"Why this matters now.\" | Ready: CI +0.14 to +0.65 points; 2 approved cohorts; none opted out."},
    {"id": "slide03", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "$3.8M spent at breakeven, with the signal unexplained",
            ("BODY", 1): "19 campaigns × $200,000 since Q1 2022; the latest campaign accepted at 2.5% against a 3% breakeven",
            ("BODY", 0): "Suburban middle-class Gas and Groceries acceptance rose from 7.5% to 21.5%, but nobody can say why\nThe board wants +8% new Gold cards by year 3\nPrescreened offers are firm offers, and the selection criteria must be kept for 3 years (FCRA)\nFood, grocery and restaurant spend is over 20% of US card volume (CFPB, 2024)"},
     "size": {"BODY": 18},
     "notes": N + "Say: 19 campaigns at $200,000 each: $3.8 million, at about breakeven, and the latest came in at 2.5%. Meanwhile the board wants 8% more cards, and examiners expect you to show your selection criteria. Every quarter you wait is another $200,000 campaign at breakeven. | Point: the red line, then the four bullets. | Next: \"So what changes?\" | Ready: 3% breakeven is your $200K per 600 cards; FCRA keeps criteria 3 years."},
    {"id": "slide04", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "From the vendor's black box to a bank-owned process",
            ("BODY", 2): "Same customers, same offers: what changes is who decides and what can be shown",
            ("SUBTITLE", 0): "Today: the vendor decides",
            ("BODY", 0): "Targets come from a model the bank cannot see\nOne dimension at a time: city, or income, or age\nWeeks of write-ups after each report\nData leaves by SFTP; no lineage",
            ("SUBTITLE", 1): "Tomorrow: the bank decides",
            ("BODY", 1): "The bank scores its own customers; analysts approve\nCohorts by region, income, credit and offer\nDashboards, Genie and a drafted write-up on day one\nGoverned in Unity Catalog; every list traceable"},
     "size": {"SUBTITLE": 20, "BODY": 17},
     "notes": N + "Say: Same customers, same offers, and the vendor still mails them. What changes is who decides who gets them, and what you can show afterwards: the bank scores its own customers, sees cohorts in several dimensions at once, and every list can be traced. | Point: left column, then right. | Next: \"Here is how it works.\" | Ready: no change to offer fulfilment."},
    {"id": "slide05", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "Six sources in; only two decisions need a person",
            ("BODY", 1): "One serverless quarterly job runs every step; people approve the targets and the write-up"},
     "flow": True,
     "notes": N + "Say: Six sources land each quarter, and one serverless job runs every step, all inside Unity Catalog, so access follows the person in every tool. Only two decisions need a person: approving the target profiles and approving the write-up. And we wrote the pass marks before we saw the results. Two claims failed, and we report them as failed. The AI drafts didn't pass either, so a person approves every one. | Point: sources on the left, through the Unity Catalog box, the App card on the right, then the Tested line. | Next: \"Here is what it means for each of you.\" | Ready: 22 quality rules; 149 files reconciled, 1 planted break caught; strain AUC gain 0.0069 vs 0.01 rule; grocery prices -0.57; deployed from one bundle."},
    {"id": "slide07", "master": "Databricks Theme: Light", "layout": "9 Content B - 2 Column",
     "ph": {("TITLE", 0): "Each leader gets their own KPIs moved",
            ("BODY", 2): "Numbers from the test campaigns and the next campaign's forecast",
            ("SUBTITLE", 0): "Chief Data Officer",
            ("BODY", 0): "Acceptance vs 5%: the model's top quarter at 5.89%\n9 of 106 cohorts expected at or above 5% next campaign\nBoard target: 2,325 cards in 2025, 2,511 by year 3",
            ("SUBTITLE", 1): "EVP - Data Analytics",
            ("BODY", 1): "All 106 reportable cohorts analysed in-house\nGenie answers 10 of 10 benchmark questions\nWrite-ups drafted on file landing, reviewed by analysts"},
     "size": {"SUBTITLE": 20, "BODY": 17},
     "notes": N + "Say: For the CDO: acceptance against the 5% threshold, with 9 of 106 cohorts forecast to clear it next campaign. For the EVP: every cohort analysed in-house, with plain-English answers in seconds. Which of these do you report upward first? | Point: CDO column, then EVP. | Next: \"What is it worth?\" | Ready: 9 of 106 is a forecast; Genie 10 of 10 benchmarks."},
    {"id": "slide08", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The value case, with every assumption shown",
            ("BODY", 3): "Illustrative values, not results; the bank's own numbers match the vendor's within 0.04 points",
            ("SUBTITLE", 0): "$533K a year", ("BODY", 0): "Acceptance from 3% to 5% on 20,000 offers: +400 cards a campaign. Assumes $333 a card ($200K / 600 at breakeven), 4 campaigns",
            ("SUBTITLE", 1): "$120K a year", ("BODY", 1): "Analyst time once drafts pass review. Assumes 5 analysts, up to 3 weeks a quarter, two thirds less, $3,000 a week",
            ("SUBTITLE", 2): "2,511 cards", ("BODY", 2): "Board target by year 3 (+8% on 2,325 in 2025); 5% on 80,000 offers would give 4,000"},
     "size": {"SUBTITLE": 26, "BODY": 16},
     "notes": N + "Say: If acceptance moves from 3% to 5%, that's about $533,000 a year at your own breakeven value of $333 a card. Analyst time adds about $120,000, but only once the drafts pass review. I'm not claiming any saving on the vendor fee. The value comes from more cards. | Point: each card's assumption line. | Next: \"How we would prove it with your data.\" | Ready: $333 a card; 4 campaigns a year; illustrative, not a result."},
    {"id": "slide11", "master": "Databricks Theme: Light", "layout": "13 Content C - 3 Column Cards",
     "ph": {("TITLE", 0): "The ask: approve a bounded pilot on real offers",
            ("BODY", 3): "Success: the bank half at or above 5% and above the vendor half (CI above 0), with no fair-lending flag",
            ("SUBTITLE", 0): "Phase 1: shadow", ("BODY", 0): "Score the next campaign next to the vendor's list; no change to who gets offers",
            ("SUBTITLE", 1): "Phase 2: split test", ("BODY", 1): "The following campaign: half the offers from bank-approved cohorts, half from the vendor",
            ("SUBTITLE", 2): "The ask", ("BODY", 2): "Approve phase 1; kickoff Thursday, December 17, with a campaign owner and a fair-lending reviewer"},
     "size": {"SUBTITLE": 22, "BODY": 17},
     "notes": N + "Say: Phase 1 scores your next campaign in shadow, with no change to who gets offers. Phase 2 splits one campaign so the comparison is fair. The pass mark is written down today. Your risk is limited to one campaign. So, will you approve phase 1? I'd like a 30-minute kickoff on Thursday, December 17, with your campaign operations owner and a fair-lending reviewer. Before you answer, let me show you it working. | Point: the success line, then The ask. | Next: \"Let me show you.\" | Ready: two quarters; masked real feeds; after the demo, come back to the ask and stop talking."},
    {"id": "slide06", "master": "Databricks Theme: Light", "layout": "7 Content A - Basic",
     "ph": {("TITLE", 0): "What you'll see: four stops in the app",
            ("BODY", 1): "Watch for the 5% threshold, the region filter, the approval and the AI draft labels"},
     "cards": [("1  Campaign results", "Watch: the latest campaign at 2.5%, under the 3% breakeven line"),
               ("2  Cohort explorer", "Watch: suburban cells turn teal; a regional analyst sees one region"),
               ("3  Target profiles", "Watch: model drivers, the AI draft labelled, and Approve writing to the history"),
               ("4  Ask Genie", "Watch: a plain-English answer with its SQL; it declines personal data")],
     "notes": N + "Say: Four stops. Watch for three things: the 5% line, what a regional analyst can and can't see, and the AI draft labelled for review. | Point: the four cards. | Next: open the app. | Ready: the demo uses the live app on synthetic data; after stop 4, close with the ask from the pilot slide (Thursday, December 17)."},
]


def write_text_files():
    """Slide text for the repository (under 9,000 characters); speaker notes go to a private file outside the repo."""
    t = ["# Deck: slide text", "", "Plain-text copy of `deck/deck.pdf`, generated by `tools/build_deck.py`.", ""]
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
            t.append("- Diagram: inside the Unity Catalog and governance layer, Lakeflow (22 quality rules; 149 files reconciled), the gold layer (cohort metrics, one 12-task job), Model + AI (reason codes per offer; every AI draft approved by a person) and Lakebase (cohort scores only; approvals and history); 6 sources (5 bank systems + BLS prices) on the left; Genie space and the Databricks App on the right, where a person approves the targets and the write-up; 4 personas: row filters, masks, lineage raw file to target list; Tested: rules written before results; 2 claims reported as not met; no age group below 0.8")
        t.append("")
        n += [f"**{i}. {title}**", sp["notes"], ""]
    open("archive/DECK_TEXT.md", "w").write("\n".join(t))
    notes_dir = os.path.expanduser("~/febar_private")
    os.makedirs(notes_dir, exist_ok=True)
    open(os.path.join(notes_dir, "SPEAKER_NOTES.md"), "w").write("\n".join(n))


def box(sid, oid, x, y, w, h, text, fill, color, size=15, bold_first=True, outline=None, align="CENTER"):
    out = [{"createShape": {"objectId": oid, "shapeType": "ROUND_RECTANGLE", "elementProperties": {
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
    sl = call("GET", f"https://slides.googleapis.com/v1/presentations/{pid}/pages/slide05")
    olds = [e["objectId"] for e in sl.get("pageElements", []) if not e.get("shape", {}).get("placeholder")]
    batch(pid, [{"deleteObject": {"objectId": o}} for o in olds] + arch("slide05"))
    return {"dropped": drop, "order": want, "text_changed": changed, "skipped_hand_edits": skipped}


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
    if sp.get("flow"):
        reqs += arch(sid)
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
