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


workflow_id = "4c86iWvLX3MF6Q60"
workflow = api(f"/workflows/{workflow_id}")
search = next(node for node in workflow["nodes"] if node["name"] == "Buscar primera oportunidad real del stage")
extract = next(node for node in workflow["nodes"] if node["name"] == "Tomar solo la primera oportunidad")
wait = next(node for node in workflow["nodes"] if node["name"] == "Esperar 2 segundos")
move = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")

# For this isolated test, bypass contact lookup and custom-field validation.
connections = workflow["connections"]
connections[extract["name"]] = {"main": [[{"node": wait["name"], "type": "main", "index": 0}]]}
connections[wait["name"]] = {"main": [[{"node": move["name"], "type": "main", "index": 0}]]}
connections.pop("Obtener contacto completo - LIBRES", None)
connections.pop("Filtrar RNqq con archivo", None)

# Use the documented update endpoint and send both destination identifiers.
move["parameters"]["method"] = "PUT"
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}"
move["parameters"].pop("bodyParameters", None)
move["parameters"]["sendBody"] = True
move["parameters"]["specifyBody"] = "json"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"
move["parameters"].setdefault("options", {}).update({"response": {"response": {"fullResponse": True, "neverError": True}}})
move["retryOnFail"] = False

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "PRUEBA - LIBRES mover 1 oportunidad SIN VALIDAR",
    "nodes": workflow["nodes"],
    "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "path": [search["name"], extract["name"], wait["name"], move["name"]],
    "method": move["parameters"]["method"], "url": move["parameters"]["url"],
}, indent=2, ensure_ascii=False))
