#!/bin/bash
# Run some or all tasks of a bundle job and print each task's last JSON output line.
# Usage: tools/run_tasks.sh <job name> '<json list of task keys, [] = all>' ['<job parameters json>']
# Profile: $DATABRICKS_PROFILE (default febar). Needs the Databricks CLI.
PROFILE=${DATABRICKS_PROFILE:-febar}
JOB=$(databricks jobs list --profile "$PROFILE" -o json 2>/dev/null | python3 -c "import sys,json;t=sys.stdin.read();d=json.loads(t[t.find('['):]);print([j['job_id'] for j in d if j['settings']['name']=='$1'][0])")
P=${3:-"{}"}
RID=$(databricks jobs run-now --profile "$PROFILE" --no-wait --json "{\"job_id\": $JOB, \"only\": $2, \"job_parameters\": $P}" -o json 2>/dev/null | python3 -c "import sys,re;print(re.search(r'\"run_id\":\s*(\d+)',sys.stdin.read()).group(1))")
for i in $(seq 1 120); do
  S=$(databricks jobs get-run "$RID" --profile "$PROFILE" -o json 2>/dev/null | python3 -c "import sys,json;t=sys.stdin.read();d=json.loads(t[t.find('{'):]);print(d['state'].get('life_cycle_state'),d['state'].get('result_state'))")
  case "$S" in TERMINATED*|INTERNAL_ERROR*) break;; esac; sleep 15
done
echo "run $RID: $S"
databricks jobs get-run "$RID" --profile "$PROFILE" -o json 2>/dev/null | PROFILE="$PROFILE" python3 -c "
import sys,json,subprocess,re,os;t=sys.stdin.read();d=json.loads(t[t.find('{'):])
for x in d['tasks']:
  o=subprocess.run(['databricks','jobs','get-run-output',str(x['run_id']),'--profile',os.environ['PROFILE'],'-o','json'],capture_output=True,text=True).stdout
  j=json.loads(o[o.find('{'):]) if '{' in o else {}
  logs=(j.get('logs') or '').strip().splitlines(); err=re.sub(r'\x1b\[[0-9;]*m','',j.get('error') or '')
  print(x['task_key'], x['state'].get('result_state'), '|', (logs[-1][:1500] if logs else ''), '|', err[:900])"
