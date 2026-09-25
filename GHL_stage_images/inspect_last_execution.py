import json
import sys
import urllib.parse
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


workflow_id = sys.argv[1]
env = load_env(".env.local")
query = urllib.parse.urlencode({"workflowId": workflow_id, "limit": 5, "includeData": "true"})
request = urllib.request.Request(
    env["N8N_BASE_URL"].rstrip("/") + "/api/v1/executions?" + query,
    headers={"Accept": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]},
)
with urllib.request.urlopen(request, timeout=60) as response:
    payload = json.loads(response.read().decode("utf-8"))

results = []
for execution in payload.get("data", []):
    result_data = execution.get("data", {}).get("resultData", {})
    error = result_data.get("error") or {}
    run_data = result_data.get("runData", {})
    last_node = result_data.get("lastNodeExecuted")
    node_runs = run_data.get(last_node, []) if last_node else []
    output_count = None
    if node_runs:
        main = node_runs[-1].get("data", {}).get("main", [])
        output_count = sum(len(output or []) for output in main)
    results.append({
        "id": execution.get("id"),
        "status": execution.get("status"),
        "startedAt": execution.get("startedAt"),
        "stoppedAt": execution.get("stoppedAt"),
        "finished": execution.get("finished"),
        "lastNodeExecuted": last_node,
        "lastNodeOutputItems": output_count,
        "errorMessage": error.get("message"),
        "errorDescription": error.get("description"),
    })

print(json.dumps(results, indent=2, ensure_ascii=False))
