"""Tiny helper: run SQL on the serverless SQL warehouse through the Databricks CLI
(Statement Execution API). Used by the evidence collectors. Read-only by convention.

    from dbsql import run_sql
    cols, rows = run_sql("SELECT 1", profile="febar")
"""

import json
import subprocess
import time

WAREHOUSE_NAME = "Serverless Starter Warehouse"
_wh = {}


def _cli(args, profile, payload=None):
    cmd = ["databricks", *args, "--profile", profile]
    if payload is not None:
        cmd += ["--json", json.dumps(payload)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"CLI failed: {' '.join(args)}: {r.stderr[-800:]}")
    t = r.stdout
    i = min([k for k in (t.find("["), t.find("{")) if k >= 0])
    return json.loads(t[i:])


def warehouse_id(profile):
    if profile not in _wh:
        whs = _cli(["warehouses", "list", "-o", "json"], profile)
        _wh[profile] = [w["id"] for w in whs if w["name"] == WAREHOUSE_NAME][0]
    return _wh[profile]


def run_sql(sql, profile, timeout_s=600):
    body = {"warehouse_id": warehouse_id(profile), "statement": sql, "wait_timeout": "50s",
            "disposition": "INLINE", "format": "JSON_ARRAY"}
    res = _cli(["api", "post", "/api/2.0/sql/statements"], profile, body)
    start = time.time()
    while res["status"]["state"] in ("PENDING", "RUNNING"):
        if time.time() - start > timeout_s:
            raise TimeoutError(sql[:80])
        time.sleep(3)
        res = _cli(["api", "get", f"/api/2.0/sql/statements/{res['statement_id']}"], profile)
    if res["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(f"{res['status']}\n{sql[:300]}")
    cols = [c["name"] for c in res.get("manifest", {}).get("schema", {}).get("columns", [])]
    rows = res.get("result", {}).get("data_array", []) or []
    return cols, rows


def table(cols, rows, max_width=40):
    """Plain-text table for evidence files."""
    cells = [[("" if v is None else str(v))[:max_width] for v in r] for r in rows]
    w = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(cols)]
    out = [" | ".join(c.ljust(w[i]) for i, c in enumerate(cols)), "-+-".join("-" * x for x in w)]
    out += [" | ".join(r[i].ljust(w[i]) for i in range(len(cols))) for r in cells]
    return "\n".join(out)
