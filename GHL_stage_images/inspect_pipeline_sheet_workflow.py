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
request = urllib.request.Request(
    f"{env['N8N_BASE_URL'].rstrip('/')}/api/v1/workflows/HALThvDPIdpeUtwi",
    headers={"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json"},
)
with urllib.request.urlopen(request, timeout=60) as response:
    workflow = json.loads(response.read().decode("utf-8"))

print(json.dumps({
    "id": workflow["id"],
    "name": workflow["name"],
    "active": workflow["active"],
    "nodes": [
        {
            "name": node["name"],
            "type": node["type"],
            "position": node.get("position"),
            "parameters": node.get("parameters"),
        }
        for node in workflow["nodes"]
        if node["name"] == "Append or update row in sheet1" or
           "pipeline" in node["name"].lower() or
           (node["type"] == "n8n-nodes-base.httpRequest" and "pipelines" in json.dumps(node.get("parameters", {})))
    ],
    "connections": workflow["connections"],
}, indent=2, ensure_ascii=True))
