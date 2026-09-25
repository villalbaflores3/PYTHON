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


workflow_id = "Bs8Y56NZGqXSLpKa"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
connections = workflow["connections"]

compare_name = "Contactos del Sheet que no están en FUA"
lookup_name = "Buscar oportunidad origen por Contact ID"
select_name = "Conservar oportunidad del pipeline origen"
loop_name = "Mover uno por uno"
wait_name = "Esperar 1.5 segundos"
move_name = "Mover al pipeline y stage destino"
done_name = "FASE 2 terminada"

nodes = [node for node in nodes if node["name"] not in {lookup_name, select_name}]

lookup = {
    "parameters": {
        "url": "https://services.leadconnectorhq.com/opportunities/search",
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendQuery": True,
        "queryParameters": {"parameters": [
            {"name": "locationId", "value": "rOffiuhlTR58AGMnG1BF"},
            {"name": "contactId", "value": "={{ $json.contactId }}"},
            {"name": "status", "value": "all"},
            {"name": "limit", "value": "100"},
        ]},
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "Accept", "value": "application/json"},
            {"name": "Version", "value": "v3"},
        ]},
        "options": {"batching": {"batch": {"batchSize": 1, "batchInterval": 1500}}},
    },
    "id": str(uuid.uuid4()), "name": lookup_name,
    "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [1190, 260],
    "retryOnFail": True, "maxTries": 5, "waitBetweenTries": 10000,
    "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
}

select = {
    "parameters": {"jsCode": """const responses = $input.all();
const contacts = $('Contactos del Sheet que no están en FUA').all();
const sourcePipelineId = 'dUYKSt8FLLuvutkBf8nQ';
const targetPipelineId = 'zOvZfrZhx9CizWRMOjIP';
const targetStageId = '2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac';
const output = [];
for (let index = 0; index < responses.length; index++) {
  const source = contacts[index]?.json ?? {};
  const opportunities = responses[index].json.opportunities ?? responses[index].json.body?.opportunities ?? [];
  const opportunity = opportunities.find(item => item.pipelineId === sourcePipelineId);
  if (!opportunity?.id) continue;
  output.push({ json: {
    contactId: source.contactId,
    rfc: source.rfc ?? '',
    opportunityId: opportunity.id,
    opportunityName: opportunity.name ?? '',
    sourcePipelineId,
    targetPipelineId,
    targetStageId
  }});
}
return output;"""},
    "id": str(uuid.uuid4()), "name": select_name,
    "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [1430, 260],
}
nodes.extend([lookup, select])

loop = next(node for node in nodes if node["name"] == loop_name)
wait = next(node for node in nodes if node["name"] == wait_name)
move = next(node for node in nodes if node["name"] == move_name)
done = next(node for node in nodes if node["name"] == done_name)
loop["position"] = [1670, 260]
done["position"] = [1910, 150]
wait["position"] = [1910, 360]
move["position"] = [2150, 360]

move["parameters"]["method"] = "PUT"
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}"
move["parameters"]["sendBody"] = True
move["parameters"]["specifyBody"] = "json"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"
move["retryOnFail"] = True
move["maxTries"] = 5
move["waitBetweenTries"] = 10000

connections[compare_name] = {"main": [[{"node": lookup_name, "type": "main", "index": 0}]]}
connections[lookup_name] = {"main": [[{"node": select_name, "type": "main", "index": 0}]]}
connections[select_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}
connections[loop_name] = {"main": [
    [{"node": done_name, "type": "main", "index": 0}],
    [{"node": wait_name, "type": "main", "index": 0}],
]}
connections[wait_name] = {"main": [[{"node": move_name, "type": "main", "index": 0}]]}
connections[move_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "FASE 2 - Cruzar FUA y mover restantes desde Sheet",
    "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "reconnected": True, "sourcePipeline": "dUYKSt8FLLuvutkBf8nQ",
    "targetPipeline": "zOvZfrZhx9CizWRMOjIP", "targetStage": "2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac",
    "lookupDelayMs": 1500, "moveDelaySeconds": 1.5,
}, indent=2, ensure_ascii=False))
