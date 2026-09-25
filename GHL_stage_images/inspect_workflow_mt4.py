import json
import sys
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


env = load_env(".env.local")
workflow_id = sys.argv[1] if len(sys.argv) > 1 else "MT4rXFLp5KqMWr6R"
request = urllib.request.Request(
    env["N8N_BASE_URL"].rstrip("/") + f"/api/v1/workflows/{workflow_id}",
    headers={"Accept": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]},
)
with urllib.request.urlopen(request, timeout=60) as response:
    workflow = json.loads(response.read().decode("utf-8"))

interesting = []
for node in workflow["nodes"]:
    if node["type"] in {
        "n8n-nodes-base.webhook",
        "n8n-nodes-base.executeWorkflowTrigger",
        "n8n-nodes-base.httpRequest",
        "n8n-nodes-base.switch",
        "n8n-nodes-base.if",
    }:
        credentials = node.get("credentials", {}).get("httpHeaderAuth")
        interesting.append({
            "name": node["name"],
            "type": node["type"],
            "credential": credentials,
            "url": node.get("parameters", {}).get("url"),
        })

print(json.dumps({
    "id": workflow["id"],
    "name": workflow["name"],
    "active": workflow.get("active"),
    "versionId": workflow.get("versionId"),
    "activeVersionId": workflow.get("activeVersionId"),
    "versionCounter": workflow.get("versionCounter"),
    "nodes": interesting,
    "connections": workflow["connections"],
}, indent=2, ensure_ascii=False))
