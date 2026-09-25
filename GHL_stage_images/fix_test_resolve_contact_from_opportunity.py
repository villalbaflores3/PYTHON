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
base_url = env["N8N_BASE_URL"].rstrip("/")
headers = {"Accept": "application/json", "Content-Type": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base_url}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "4c86iWvLX3MF6Q60"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
fixed = next(node for node in nodes if node["name"] == "Primer registro fijo de prueba")
contact = next(node for node in nodes if node["name"] == "Obtener contacto completo - LIBRES")

fixed["parameters"]["jsCode"] = """return [{ json: {
  locationId: 'rOffiuhlTR58AGMnG1BF',
  sourceStageId: '76877b78-3b70-4e1c-9b9e-ea5cd7e7052e',
  targetPipelineId: 'zOvZfrZhx9CizWRMOjIP',
  targetStageId: 'd6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1',
  opportunityId: 'gcDAQM025X8WuRxuRUR'
} }];"""

get_opportunity = {
    "parameters": {
        "url": "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}",
        "authentication": "genericCredentialType",
        "genericAuthType": "httpHeaderAuth",
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "Accept", "value": "application/json"},
            {"name": "Version", "value": "2021-07-28"},
        ]},
        "options": {},
    },
    "id": str(uuid.uuid4()),
    "name": "Obtener oportunidad real",
    "type": "n8n-nodes-base.httpRequest",
    "typeVersion": 4.2,
    "position": [460, 160],
    "credentials": contact["credentials"],
}

normalize = {
    "parameters": {
        "jsCode": """const base = $('Primer registro fijo de prueba').first().json;
const opportunity = $json.opportunity ?? $json;
const contactId = opportunity.contactId ?? opportunity.contact?.id;
if (!contactId) throw new Error('La oportunidad no devolvio contactId');
return [{ json: {
  ...base,
  opportunityId: opportunity.id ?? base.opportunityId,
  opportunityName: opportunity.name ?? '',
  opportunityStatus: opportunity.status ?? 'open',
  monetaryValue: opportunity.monetaryValue ?? 0,
  assignedTo: opportunity.assignedTo ?? null,
  contactId,
  contactName: opportunity.contact?.name ?? opportunity.contact?.fullName ?? ''
} }];"""
    },
    "id": str(uuid.uuid4()),
    "name": "Extraer contactId real",
    "type": "n8n-nodes-base.code",
    "typeVersion": 2,
    "position": [680, 160],
}

nodes = [node for node in nodes if node["name"] not in {"Obtener oportunidad real", "Extraer contactId real"}]
nodes.extend([get_opportunity, normalize])
contact["position"] = [900, 260]

connections = workflow["connections"]
connections[fixed["name"]] = {"main": [[{"node": get_opportunity["name"], "type": "main", "index": 0}]]}
connections[get_opportunity["name"]] = {"main": [[{"node": normalize["name"], "type": "main", "index": 0}]]}
connections[normalize["name"]] = {"main": [[{"node": contact["name"], "type": "main", "index": 0}]]}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({"id": updated["id"], "active": updated["active"], "resolvesContactId": True}, indent=2))
