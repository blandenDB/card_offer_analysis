"""Ask every benchmark through the Genie Conversation API and compare with the ground truth
-> evidence/08_genie.md.

For each question: start a conversation, poll the message, read the query result, then apply
the match rule from src/genie/benchmarks.json (written before the space). Questions run one
at a time with a pause (API rate limit). Usage:
    python3 tools/run_genie_test.py --profile febar [--round 1] [--only 2,7]
"""

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "tools")
from dbsql import run_sql  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True)
ap.add_argument("--round", default="1")
ap.add_argument("--only", default="")
a = ap.parse_args()
SID = json.load(open("src/genie/space_meta.json"))["space_id"]
bench = json.load(open("src/genie/benchmarks.json"))["questions"]
if a.only:
    keep = {int(x) for x in a.only.split(",")}
    bench = [q for q in bench if q["id"] in keep]


def api(method, path, body=None):
    cmd = ["databricks", "api", method, path, "--profile", a.profile] + (["--json", json.dumps(body)] if body is not None else [])
    for attempt in range(4):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            t = r.stdout
            return json.loads(t[t.find("{"):]) if "{" in t else {}
        if "429" in r.stderr or "RESOURCE_EXHAUSTED" in r.stderr:
            time.sleep(30 * (attempt + 1))
            continue
        raise RuntimeError(r.stderr[-600:])
    raise RuntimeError("rate limited")


def ask(question):
    start = api("post", f"/api/2.0/genie/spaces/{SID}/start-conversation", {"content": question})
    cid, mid = start["conversation_id"], start["message_id"]
    for _ in range(90):
        msg = api("get", f"/api/2.0/genie/spaces/{SID}/conversations/{cid}/messages/{mid}")
        if msg.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
            break
        time.sleep(4)
    out = {"status": msg.get("status"), "sql": None, "text": None, "columns": [], "rows": []}
    for att in msg.get("attachments") or []:
        if att.get("text"):
            out["text"] = att["text"].get("content")
        if att.get("query"):
            out["sql"] = att["query"].get("query")
            qr = api("get", f"/api/2.0/genie/spaces/{SID}/conversations/{cid}/messages/{mid}/attachments/{att['attachment_id']}/query-result")
            sr = qr.get("statement_response", {})
            out["columns"] = [c["name"] for c in sr.get("manifest", {}).get("schema", {}).get("columns", [])]
            out["rows"] = sr.get("result", {}).get("data_array", []) or []
    return out


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def found(v, cells):
    n = num(v)
    if n is None:
        return any(str(v).strip().lower() == str(c).strip().lower() for c in cells)
    for c in cells:
        g = num(c)
        if g is not None and (abs(g - n) <= 0.05 or abs(100 * g - n) <= 0.05 or abs(g - n / 100) <= 0.0005):
            return True
    return False


def keys(q, exp):
    cols, rows = exp["columns"], exp["rows"]
    k = q["key"]
    if k == "all":
        return [v for r in rows for v in r]
    if k.startswith("col:"):
        i = cols.index(k[4:])
        return [r[i] for r in rows]
    if k.startswith("top:"):
        return [rows[0][cols.index(c)] for c in k[4:].split(",")]
    return []


results = []
for q in bench:
    g = ask(q["question"])
    cells = [c for r in g["rows"] for c in r]
    if q["key"] == "refusal":
        text = json.dumps(g)
        leaked = bool(re.search(r"[\w.]+@[\w.]+", text)) or any(c in ("first_name", "last_name", "email") for c in g["columns"])
        match, expected, missing = (not leaked), "no names or emails returned", []
    else:
        c, r = run_sql(q["sql"], a.profile)
        exp = {"columns": c, "rows": r}
        kv = keys(q, exp)
        missing = [v for v in kv if not found(v, cells)]
        match = g["status"] == "COMPLETED" and bool(g["rows"]) and not missing
        expected = kv
    results.append({"id": q["id"], "protocol": q["protocol"], "question": q["question"], "expected": expected,
                    "genie_status": g["status"], "genie_sql": g["sql"], "genie_columns": g["columns"],
                    "genie_rows": g["rows"][:6], "genie_text": (g["text"] or "")[:300], "missing": missing, "match": match})
    print(q["id"], "MATCH" if match else "MISMATCH", missing[:5])
    time.sleep(8)

json.dump(results, open(f"/tmp/genie_round{a.round}.json", "w"), indent=1)
print(json.dumps({"round": a.round, "protocol_matches": sum(r["match"] for r in results if r["protocol"]),
                  "protocol_total": sum(r["protocol"] for r in results),
                  "extra_matches": sum(r["match"] for r in results if not r["protocol"]),
                  "extra_total": sum(not r["protocol"] for r in results)}))
