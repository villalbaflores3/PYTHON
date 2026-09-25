import copy
import json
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
base = env["N8N_BASE_URL"].rstrip("/")
headers = {"Accept": "application/json", "Content-Type": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(f"{base}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


source = api("/workflows/6dnHoGflilptN420")
workflow_id = "4c86iWvLX3MF6Q60"
test = api(f"/workflows/{workflow_id}")

search = copy.deepcopy(next(node for node in source["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES"))
search["id"] = str(uuid.uuid4())
search["name"] = "Buscar primera oportunidad real del stage"
search["position"] = [250, 260]
search["parameters"].pop("options", None)
search["parameters"].pop("pagination", None)
query = search["parameters"].setdefault("queryParameters", {}).setdefault("parameters", [])

def set_query(name, value):
    field = next((entry for entry in query if entry.get("name") == name), None)
    if field is None:
        query.append({"name": name, "value": value})
    else:
        field["value"] = value


set_query("location_id", "rOffiuhlTR58AGMnG1BF")
set_query("pipeline_stage_id", "76877b78-3b70-4e1c-9b9e-ea5cd7e7052e")
set_query("limit", "1")
# Remove alternate filters that could reject or broaden this test.
query[:] = [entry for entry in query if entry.get("name") in {"location_id", "pipeline_stage_id", "limit"}]

extract = {
    "parameters": {"jsCode": """const opportunities = $json.opportunities ?? $json.body?.opportunities ?? [];
const opportunity = opportunities[0];
if (!opportunity) throw new Error('El stage no devolvio oportunidades');
const contactId = opportunity.contactId ?? opportunity.contact?.id;
if (!contactId) throw new Error('La primera oportunidad no contiene contactId');
return [{ json: {
  locationId: opportunity.locationId ?? 'rOffiuhlTR58AGMnG1BF',
  sourceStageId: opportunity.pipelineStageId ?? '76877b78-3b70-4e1c-9b9e-ea5cd7e7052e',
  targetPipelineId: 'zOvZfrZhx9CizWRMOjIP',
  targetStageId: 'd6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1',
  opportunityId: opportunity.id,
  opportunityName: opportunity.name ?? '',
  opportunityStatus: opportunity.status ?? 'open',
  monetaryValue: opportunity.monetaryValue ?? 0,
  assignedTo: opportunity.assignedTo ?? null,
  contactId,
  contactName: opportunity.contact?.name ?? opportunity.contact?.fullName ?? ''
} }];"""},
    "id": str(uuid.uuid4()), "name": "Tomar solo la primera oportunidad",
    "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [500, 260],
}

remove = {"Primer registro fijo de prueba", "Obtener oportunidad real", "Extraer contactId real", search["name"], extract["name"]}
nodes = [node for node in test["nodes"] if node["name"] not in remove]
nodes.extend([search, extract])
manual = next(node for node in nodes if node["name"] == "Ejecutar manualmente")
contact = next(node for node in nodes if node["name"] == "Obtener contacto completo - LIBRES")
field_filter = next(node for node in nodes if node["name"] == "Filtrar RNqq con archivo")
field_filter["parameters"]["jsCode"] = field_filter["parameters"]["jsCode"].replace(
    "$('Primer registro fijo de prueba').all()", "$('Tomar solo la primera oportunidad').all()"
)

connections = test["connections"]
for name in list(connections):
    if name in remove:
        del connections[name]
connections[manual["name"]] = {"main": [[{"node": search["name"], "type": "main", "index": 0}]]}
connections[search["name"]] = {"main": [[{"node": extract["name"], "type": "main", "index": 0}]]}
connections[extract["name"]] = {"main": [[{"node": contact["name"], "type": "main", "index": 0}]]}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": test["name"], "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": test.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({"id": updated["id"], "active": updated["active"], "limit": 1, "usesRealSearch": True}, indent=2))
