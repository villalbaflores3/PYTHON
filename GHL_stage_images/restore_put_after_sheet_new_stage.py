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
target_pipeline_id = "zOvZfrZhx9CizWRMOjIP"
target_stage_id = "2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
connections = workflow["connections"]

extract = next(node for node in nodes if node["name"] == "Extraer oportunidades con contacto")
extract["parameters"]["jsCode"] = extract["parameters"]["jsCode"].replace(
    "targetPipelineId: 'zOvZfrZhx9CizWRMOjIP'",
    f"targetPipelineId: '{target_pipeline_id}'",
)
import re
extract["parameters"]["jsCode"] = re.sub(
    r"targetStageId:\s*'[^']+'",
    f"targetStageId: '{target_stage_id}'",
    extract["parameters"]["jsCode"],
)

sheet_name = "Guardar datos en Google Sheet"
restore_name = "Recuperar todos para mover"
loop_name = "Una oportunidad a la vez"
wait_name = "Esperar 1.5 segundos"
move_name = "Mover oportunidad al nuevo stage"

restore = next((node for node in nodes if node["name"] == restore_name), None)
if restore is None:
    restore = {
        "parameters": {"jsCode": "return $('Filtrar RNqq con archivo').all().map(item => ({ json: item.json }));"},
        "id": str(uuid.uuid4()), "name": restore_name,
        "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [800, 240],
    }
    nodes.append(restore)

loop = next((node for node in nodes if node["name"] == loop_name), None)
if loop is None:
    loop = {
        "parameters": {"batchSize": 1, "options": {}}, "id": str(uuid.uuid4()), "name": loop_name,
        "type": "n8n-nodes-base.splitInBatches", "typeVersion": 3, "position": [1040, 240],
    }
    nodes.append(loop)

wait = next((node for node in nodes if node["name"] == wait_name), None)
if wait is None:
    wait = {
        "parameters": {"amount": 1.5, "unit": "seconds"}, "id": str(uuid.uuid4()), "name": wait_name,
        "type": "n8n-nodes-base.wait", "typeVersion": 1.1, "position": [1280, 352],
        "webhookId": str(uuid.uuid4()),
    }
    nodes.append(wait)

move = next((node for node in nodes if node["name"] == move_name), None)
if move is None:
    move = {
        "parameters": {
            "method": "PUT",
            "url": "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [
                {"name": "Accept", "value": "application/json"},
                {"name": "Version", "value": "v3"},
                {"name": "Content-Type", "value": "application/json"},
            ]},
            "sendBody": True, "specifyBody": "json",
            "jsonBody": "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}",
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": move_name,
        "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [1520, 352],
        "retryOnFail": True, "maxTries": 5, "waitBetweenTries": 10000,
        "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
    }
    nodes.append(move)

restore["parameters"]["jsCode"] = "return $('Filtrar RNqq con archivo').all().map(item => ({ json: item.json }));"
wait["parameters"]["amount"] = 1.5
wait["parameters"]["unit"] = "seconds"

move["parameters"]["method"] = "PUT"
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}"
move["parameters"]["sendBody"] = True
move["parameters"]["specifyBody"] = "json"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"
move["retryOnFail"] = True
move["maxTries"] = 5
move["waitBetweenTries"] = 10000

connections[sheet_name] = {"main": [[{"node": restore_name, "type": "main", "index": 0}]]}
connections[restore_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}
connections[loop_name] = {
    "main": [
        [],
        [{"node": wait_name, "type": "main", "index": 0}],
    ]
}
connections[wait_name] = {"main": [[{"node": move_name, "type": "main", "index": 0}]]}
connections[move_name] = {"main": [[{"node": loop_name, "type": "main", "index": 0}]]}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "GHL - LIBRES guardar Sheet y mover al stage filtrados",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})

print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "targetPipelineId": target_pipeline_id, "targetStageId": target_stage_id,
    "delaySeconds": 1.5,
    "order": ["Filtrar RNqq con archivo", sheet_name, restore_name, loop_name, wait_name, move_name],
}, indent=2, ensure_ascii=False))
