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

batch_name = "Guardar en lotes de 1000"
done_name = "Todos los lotes guardados"
sheet_name = "Guardar datos en Google Sheet"
filter_name = "Filtrar RNqq con archivo"

nodes = [node for node in nodes if node["name"] not in {batch_name, done_name}]
batch = {
    "parameters": {"batchSize": 1000, "options": {}},
    "id": str(uuid.uuid4()), "name": batch_name,
    "type": "n8n-nodes-base.splitInBatches", "typeVersion": 3,
    "position": [560, 480],
}
done = {
    "parameters": {}, "id": str(uuid.uuid4()), "name": done_name,
    "type": "n8n-nodes-base.noOp", "typeVersion": 1,
    "position": [800, 300],
}
nodes.extend([batch, done])

sheet = next(node for node in nodes if node["name"] == sheet_name)
sheet["position"] = [800, 520]
sheet["retryOnFail"] = True
sheet["maxTries"] = 5
sheet["waitBetweenTries"] = 10000

# Keep only the sheet-saving path after the filter. Each successful batch loops back for the next 1000.
connections = workflow["connections"]
connections[filter_name] = {"main": [[{"node": batch_name, "type": "main", "index": 0}]]}
connections[batch_name] = {"main": [
    [{"node": done_name, "type": "main", "index": 0}],
    [{"node": sheet_name, "type": "main", "index": 0}],
]}
connections[sheet_name] = {"main": [[{"node": batch_name, "type": "main", "index": 0}]]}

# Remove every old downstream movement route from the active connection graph.
for old_name in [
    "Recuperar todos para mover", "Una oportunidad a la vez", "Esperar 1.5 segundos",
    "Mover oportunidad al nuevo stage", "Cambio de stage terminado",
]:
    connections.pop(old_name, None)

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "FASE 1 - LIBRES guardar Contact ID y RFC en lotes de 1000",
    "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})

print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "batchSize": 1000, "sheetRetryCount": 5,
    "movesOpportunities": "Mover oportunidad al nuevo stage" in updated["connections"],
}, indent=2, ensure_ascii=False))
