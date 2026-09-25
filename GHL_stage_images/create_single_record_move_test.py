import copy
import json
import urllib.error
import urllib.request
import uuid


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
api_key = env["N8N_API_KEY"]


def api(path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}", data=body, method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-N8N-API-KEY": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


source = api("/workflows/6dnHoGflilptN420")


def clone_node(name, position):
    node = copy.deepcopy(next(item for item in source["nodes"] if item["name"] == name))
    node["id"] = str(uuid.uuid4())
    node["position"] = position
    return node


manual = clone_node("Ejecutar manualmente", [0, 260])
contact = clone_node("Obtener contacto completo - LIBRES", [480, 260])
contact["parameters"].setdefault("options", {}).setdefault("batching", {}).setdefault("batch", {}).update({
    "batchSize": 1,
    "batchInterval": 1500,
})
field_filter = clone_node("Filtrar RNqq con archivo", [730, 260])
wait = clone_node("Esperar 2 segundos", [970, 260])
move = clone_node("Mover oportunidad al nuevo stage", [1210, 260])
move["parameters"].setdefault("options", {}).update({"response": {"response": {"fullResponse": True, "neverError": True}}})
move["retryOnFail"] = False

record = {
    "parameters": {
        "jsCode": """return [{ json: {
  locationId: 'rOffiuhlTR58AGMnG1BF',
  sourceStageId: '76877b78-3b70-4e1c-9b9e-ea5cd7e7052e',
  targetPipelineId: 'zOvZfrZhx9CizWRMOjIP',
  targetStageId: 'd6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1',
  opportunityId: 'gcDAQM025X8WuRxuRUR',
  opportunityName: 'Juanhuerta61722@gmail.Com',
  opportunityStatus: 'open',
  monetaryValue: 0,
  assignedTo: null,
  contactId: '7IqDS2a6OW0KZn5ssZzg',
  contactName: 'Juanhuerta61722@gmail.Com'
} }];"""
    },
    "id": str(uuid.uuid4()),
    "name": "Primer registro fijo de prueba",
    "type": "n8n-nodes-base.code",
    "typeVersion": 2,
    "position": [240, 260],
}

nodes = [manual, record, contact, field_filter, wait, move]
connections = {
    manual["name"]: {"main": [[{"node": record["name"], "type": "main", "index": 0}]]},
    record["name"]: {"main": [[{"node": contact["name"], "type": "main", "index": 0}]]},
    contact["name"]: {"main": [[{"node": field_filter["name"], "type": "main", "index": 0}]]},
    field_filter["name"]: {"main": [[{"node": wait["name"], "type": "main", "index": 0}]]},
    wait["name"]: {"main": [[{"node": move["name"], "type": "main", "index": 0}]]},
}

created = api("/workflows", "POST", {
    "name": "PRUEBA - LIBRES mover 1 oportunidad con INE",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": source.get("settings", {}).get("executionOrder", "v1")},
})

print(json.dumps({
    "id": created["id"],
    "name": created["name"],
    "active": created["active"],
    "opportunityId": "gcDAQM025X8WuRxuRUR",
    "contactId": "7IqDS2a6OW0KZn5ssZzg",
    "nodeCount": len(created["nodes"]),
}, indent=2, ensure_ascii=False))
