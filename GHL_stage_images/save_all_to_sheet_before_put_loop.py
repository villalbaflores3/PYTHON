import json
import urllib.request
import uuid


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
nodes = workflow["nodes"]
connections = workflow["connections"]

filter_name = "Filtrar RNqq con archivo"
sheet_name = "Guardar datos en Google Sheet"
restore_name = "Recuperar todos para mover"
loop_name = "Una oportunidad a la vez"
wait_name = "Esperar 1.5 segundos"
move_name = "Mover oportunidad al nuevo stage"

nodes = [node for node in nodes if node["name"] != restore_name]
restore = {
    "parameters": {
        "jsCode": """// Este nodo se ejecuta solo cuando Google Sheets terminó de guardar todos los registros.
return $('Filtrar RNqq con archivo').all().map(item => ({ json: item.json }));"""
    },
    "id": str(uuid.uuid4()),
    "name": restore_name,
    "type": "n8n-nodes-base.code",
    "typeVersion": 2,
    "position": [790, 240],
}
nodes.append(restore)

sheet = next(node for node in nodes if node["name"] == sheet_name)
loop = next(node for node in nodes if node["name"] == loop_name)
wait = next(node for node in nodes if node["name"] == wait_name)
move = next(node for node in nodes if node["name"] == move_name)

sheet["position"] = [560, 480]
loop["position"] = [1020, 240]
wait["position"] = [1260, 352]
move["position"] = [1500, 352]

# Phase 1: save every filtered item to Sheets. Phase 2 starts only after Sheets completes.
connections[filter_name] = {"main": [[{"node": sheet_name, "type": "main", "index": 0}]]}
connections[sheet_name] = {"main": [[{"node": restore_name, "type": "main", "index": 0}]]}
connections[restore_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}
connections[loop_name] = {
    "main": [
        [{"node": "Cambio de stage terminado", "type": "main", "index": 0}],
        [{"node": wait_name, "type": "main", "index": 0}],
    ]
}
connections[wait_name] = {"main": [[{"node": move_name, "type": "main", "index": 0}]]}
connections[move_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}

# The loop again carries the complete original item, so direct expressions are reliable.
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "order": [filter_name, sheet_name, restore_name, loop_name, wait_name, move_name],
    "delaySeconds": wait["parameters"].get("amount"),
}, indent=2, ensure_ascii=False))
