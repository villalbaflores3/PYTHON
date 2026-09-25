import json
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base_url = env["N8N_BASE_URL"].rstrip("/")
headers = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "X-N8N-API-KEY": env["N8N_API_KEY"],
}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base_url}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "4c86iWvLX3MF6Q60"
workflow = api(f"/workflows/{workflow_id}")
node = next(item for item in workflow["nodes"] if item["name"] == "Filtrar RNqq con archivo")
node["parameters"]["jsCode"] = node["parameters"]["jsCode"].replace(
    "$('Extraer oportunidades con contacto').all()",
    "$('Primer registro fijo de prueba').all()",
)

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})

fixed = next(item for item in updated["nodes"] if item["name"] == "Filtrar RNqq con archivo")
print(json.dumps({
    "id": updated["id"],
    "active": updated["active"],
    "referenceFixed": "Primer registro fijo de prueba" in fixed["parameters"]["jsCode"],
}, indent=2))
