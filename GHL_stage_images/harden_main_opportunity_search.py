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
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json", "Content-Type": "application/json"}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "6dnHoGflilptN420"
workflow = api(f"/workflows/{workflow_id}")
node = next(item for item in workflow["nodes"] if item["name"] == "Buscar todas las oportunidades - LIBRES")

node["retryOnFail"] = True
node["maxTries"] = 5
node["waitBetweenTries"] = 10000

pagination = node["parameters"].setdefault("options", {}).setdefault("pagination", {}).setdefault("pagination", {})
pagination["requestInterval"] = 3000
pagination["limitPagesFetched"] = True
pagination["maxRequests"] = 1000

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
updated_node = next(item for item in updated["nodes"] if item["name"] == node["name"])
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "retryOnFail": updated_node.get("retryOnFail"),
    "maxTries": updated_node.get("maxTries"),
    "waitBetweenTriesMs": updated_node.get("waitBetweenTries"),
    "paginationIntervalMs": updated_node["parameters"]["options"]["pagination"]["pagination"]["requestInterval"],
}, indent=2))
