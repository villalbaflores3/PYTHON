import json
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base = env["N8N_BASE_URL"].rstrip("/")
headers = {
    "X-N8N-API-KEY": env["N8N_API_KEY"],
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def api(path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base}/api/v1{path}", data=body, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "4c86iWvLX3MF6Q60"
workflow = api(f"/workflows/{workflow_id}")
node = next(item for item in workflow["nodes"] if item["name"] == "Buscar primera oportunidad real del stage")
node["parameters"]["queryParameters"] = {"parameters": [
    {"name": "locationId", "value": "rOffiuhlTR58AGMnG1BF"},
    {"name": "pipelineStageId", "value": "76877b78-3b70-4e1c-9b9e-ea5cd7e7052e"},
    {"name": "status", "value": "all"},
    {"name": "limit", "value": "1"},
]}
node["parameters"]["options"] = {}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"],
    "active": updated["active"],
    "parameters": ["locationId", "pipelineStageId", "status", "limit"],
}, indent=2))
