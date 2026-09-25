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
move = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
wait = next(node for node in workflow["nodes"] if node["name"] == "Esperar 2 segundos")

move["parameters"]["method"] = "PUT"
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}"
move["parameters"].pop("bodyParameters", None)
move["parameters"]["sendBody"] = True
move["parameters"]["specifyBody"] = "json"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"
move["parameters"].setdefault("options", {}).pop("response", None)
move["retryOnFail"] = True
move["maxTries"] = 5
move["waitBetweenTries"] = 10000

wait["name"] = "Esperar 1.5 segundos"
wait["parameters"]["amount"] = 1.5
wait["parameters"]["unit"] = "seconds"

# Rename connection keys and targets when the wait node name changes.
connections = workflow["connections"]
if "Esperar 2 segundos" in connections:
    connections[wait["name"]] = connections.pop("Esperar 2 segundos")
for source in connections.values():
    for output in source.get("main", []):
        for target in output:
            if target.get("node") == "Esperar 2 segundos":
                target["node"] = wait["name"]

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})

validation = next((node for node in updated["nodes"] if node["name"] == "Filtrar RNqq con archivo"), None)
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "method": move["parameters"]["method"], "delaySeconds": wait["parameters"]["amount"],
    "validationPreserved": validation is not None and validation["name"] in updated["connections"],
}, indent=2, ensure_ascii=False))
