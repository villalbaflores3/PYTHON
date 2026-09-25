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
            if not line or line.startswith("#") or "=" not in line:
                continue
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
        headers={"Accept": "application/json", "Content-Type": "application/json", "X-N8N-API-KEY": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


source_id = "cPKR5u6ns0EWgQKO"
target_stage = "d6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1"
source = api(f"/workflows/{source_id}")

keep_names = {
    "Ejecutar manualmente", "Configurar locations", "Seleccionar credencial por location",
    "Buscar todas las oportunidades - LIBRES", "Extraer contactos unicos",
    "Obtener contacto completo - LIBRES", "Filtrar campo RNqq vacio",
}
nodes = [copy.deepcopy(node) for node in source["nodes"] if node["name"] in keep_names]

extract = next(node for node in nodes if node["name"] == "Extraer contactos unicos")
extract["name"] = "Extraer oportunidades con contacto"
extract["parameters"]["jsCode"] = """const unique = new Map();
for (const page of $input.all()) {
  const opportunities = page.json.opportunities ?? page.json.body?.opportunities ?? [];
  for (const opportunity of opportunities) {
    const contactId = opportunity.contactId ?? opportunity.contact?.id;
    if (!opportunity.id || !contactId || unique.has(opportunity.id)) continue;
    unique.set(opportunity.id, {
      locationId: opportunity.locationId || 'rOffiuhlTR58AGMnG1BF',
      sourceStageId: opportunity.pipelineStageId || '48376c5b-3761-478d-a003-cd5054b30dee',
      targetStageId: 'd6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1',
      opportunityId: opportunity.id,
      opportunityName: opportunity.name || '',
      contactId,
      contactName: opportunity.contact?.name || opportunity.contact?.fullName || ''
    });
  }
}
return [...unique.values()].map(json => ({ json }));"""

get_contact = next(node for node in nodes if node["name"] == "Obtener contacto completo - LIBRES")
get_contact["parameters"].setdefault("options", {}).setdefault("batching", {}).setdefault("batch", {}).update({
    "batchSize": 1, "batchInterval": 1000,
})
get_contact["retryOnFail"] = True
get_contact["maxTries"] = 5
get_contact["waitBetweenTries"] = 10000

field_filter = next(node for node in nodes if node["name"] == "Filtrar campo RNqq vacio")
field_filter["name"] = "Filtrar RNqq con archivo"
field_filter["parameters"]["jsCode"] = """const responses = $input.all();
const opportunities = $('Extraer oportunidades con contacto').all();
const fieldId = 'RNqqp5NsB9BjxzMubcS5';
const output = [];
for (let index = 0; index < responses.length; index++) {
  const source = opportunities[index]?.json ?? {};
  const contact = responses[index].json.contact ?? responses[index].json;
  const fields = Array.isArray(contact.customFields) ? contact.customFields : [];
  const field = fields.find(entry => entry.id === fieldId || entry.fieldId === fieldId);
  const value = field?.value ?? field?.fieldValue ?? field?.field_value ?? null;
  const isEmpty = value === null || value === undefined ||
    (typeof value === 'string' && value.trim() === '') ||
    (Array.isArray(value) && value.length === 0) ||
    (typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0);
  if (isEmpty) continue;
  output.push({ json: { ...source, checkedFieldId: fieldId, fieldHasFile: true } });
}
return output;"""

loop_name = "Una oportunidad a la vez"
wait_name = "Esperar 2 segundos"
update_name = "Mover oportunidad al nuevo stage"
done_name = "Cambio de stage terminado"
nodes.extend([
    {
        "parameters": {"batchSize": 1, "options": {}}, "id": str(uuid.uuid4()),
        "name": loop_name, "type": "n8n-nodes-base.splitInBatches", "typeVersion": 3,
        "position": [550, 240],
    },
    {
        "parameters": {"amount": 2, "unit": "seconds"}, "id": str(uuid.uuid4()),
        "name": wait_name, "type": "n8n-nodes-base.wait", "typeVersion": 1.1,
        "position": [790, 350], "webhookId": str(uuid.uuid4()),
    },
    {
        "parameters": {
            "method": "PUT",
            "url": "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}, {"name": "Version", "value": "v3"}, {"name": "Content-Type", "value": "application/json"}]},
            "sendBody": True, "specifyBody": "json",
            "jsonBody": "={{ { pipelineStageId: $json.targetStageId } }}",
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": update_name,
        "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [1030, 350],
        "retryOnFail": True, "maxTries": 5, "waitBetweenTries": 10000,
        "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
    },
    {
        "parameters": {}, "id": str(uuid.uuid4()), "name": done_name,
        "type": "n8n-nodes-base.noOp", "typeVersion": 1, "position": [790, 120],
    },
])

connections = {
    "Ejecutar manualmente": {"main": [[{"node": "Configurar locations", "type": "main", "index": 0}]]},
    "Configurar locations": {"main": [[{"node": "Seleccionar credencial por location", "type": "main", "index": 0}]]},
    "Seleccionar credencial por location": {"main": [[{"node": "Buscar todas las oportunidades - LIBRES", "type": "main", "index": 0}]]},
    "Buscar todas las oportunidades - LIBRES": {"main": [[{"node": "Extraer oportunidades con contacto", "type": "main", "index": 0}]]},
    "Extraer oportunidades con contacto": {"main": [[{"node": "Obtener contacto completo - LIBRES", "type": "main", "index": 0}]]},
    "Obtener contacto completo - LIBRES": {"main": [[{"node": "Filtrar RNqq con archivo", "type": "main", "index": 0}]]},
    "Filtrar RNqq con archivo": {"main": [[{"node": loop_name, "type": "main", "index": 0}]]},
    loop_name: {"main": [[{"node": done_name, "type": "main", "index": 0}], [{"node": wait_name, "type": "main", "index": 0}]]},
    wait_name: {"main": [[{"node": update_name, "type": "main", "index": 0}]]},
    update_name: {"main": [[{"node": loop_name, "type": "main", "index": 0}]]},
}

settings = {}
if "executionOrder" in source.get("settings", {}):
    settings["executionOrder"] = source["settings"]["executionOrder"]
created = api("/workflows", "POST", {
    "name": "GHL - LIBRES mover stage si INE ya tiene archivo",
    "nodes": nodes, "connections": connections, "settings": settings,
})

created_filter = next(node for node in created["nodes"] if node["name"] == "Filtrar RNqq con archivo")
created_update = next(node for node in created["nodes"] if node["name"] == update_name)
print(json.dumps({
    "id": created["id"], "name": created["name"], "active": created["active"],
    "sourceStage": "48376c5b-3761-478d-a003-cd5054b30dee",
    "targetStage": target_stage,
    "checksRNqqHasFile": "if (isEmpty) continue" in created_filter["parameters"]["jsCode"],
    "updatesOpportunityStage": "$json.targetStageId" in created_update["parameters"]["jsonBody"],
    "delaySeconds": 2,
    "hasSchedule": any(node["type"] == "n8n-nodes-base.scheduleTrigger" for node in created["nodes"]),
}, indent=2, ensure_ascii=False))
