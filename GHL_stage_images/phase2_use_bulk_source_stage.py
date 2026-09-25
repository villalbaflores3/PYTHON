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

aggregate_name = "Consolidar contactos encontrados en FUA"
source_search_name = "Descargar oportunidades del stage origen"
compare_name = "Cruzar Sheet FUA y stage origen"
loop_name = "Mover uno por uno"

remove_names = {
    "Buscar oportunidad origen por Contact ID",
    "Conservar oportunidad del pipeline origen",
    "Contactos del Sheet que no están en FUA",
    aggregate_name,
    source_search_name,
    compare_name,
}
nodes = [node for node in nodes if node["name"] not in remove_names]

aggregate = {
    "parameters": {"jsCode": """const ids = new Set();
for (const page of $input.all()) {
  const opportunities = page.json.opportunities ?? page.json.body?.opportunities ?? [];
  for (const opportunity of opportunities) {
    const contactId = opportunity.contactId ?? opportunity.contact?.id;
    if (contactId) ids.add(String(contactId).trim());
  }
}
return [{ json: { fuaContactIds: [...ids] } }];"""},
    "id": str(uuid.uuid4()), "name": aggregate_name,
    "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [970, 220],
}

source_search = {
    "parameters": {
        "url": "https://services.leadconnectorhq.com/opportunities/search",
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendQuery": True,
        "queryParameters": {"parameters": [
            {"name": "locationId", "value": "rOffiuhlTR58AGMnG1BF"},
            {"name": "pipelineStageId", "value": "76877b78-3b70-4e1c-9b9e-ea5cd7e7052e"},
            {"name": "status", "value": "all"},
            {"name": "limit", "value": "100"},
        ]},
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "Accept", "value": "application/json"},
            {"name": "Version", "value": "v3"},
        ]},
        "options": {"pagination": {"pagination": {
            "parameters": {"parameters": [{"name": "page", "value": "={{ $pageCount + 1 }}"}]},
            "paginationCompleteWhen": "other",
            "completeExpression": "={{ ($response.body.opportunities || []).length < 100 }}",
            "limitPagesFetched": True, "maxRequests": 1000, "requestInterval": 3000,
        }}},
    },
    "id": str(uuid.uuid4()), "name": source_search_name,
    "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [1210, 220],
    "retryOnFail": True, "maxTries": 5, "waitBetweenTries": 10000,
    "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
}

compare = {
    "parameters": {"jsCode": """const sheetIds = new Set(
  $('Leer Contact ID y RFC del Sheet').all()
    .map(item => String(item.json.CONTACTO ?? item.json.contacto ?? item.json.contactId ?? '').trim())
    .filter(Boolean)
);
const fuaIds = new Set($('Consolidar contactos encontrados en FUA').first().json.fuaContactIds ?? []);
const targetPipelineId = 'zOvZfrZhx9CizWRMOjIP';
const targetStageId = '2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac';
const selected = new Map();
for (const page of $input.all()) {
  const opportunities = page.json.opportunities ?? page.json.body?.opportunities ?? [];
  for (const opportunity of opportunities) {
    const contactId = String(opportunity.contactId ?? opportunity.contact?.id ?? '').trim();
    if (!opportunity.id || !contactId || !sheetIds.has(contactId) || fuaIds.has(contactId) || selected.has(contactId)) continue;
    selected.set(contactId, {
      contactId,
      opportunityId: opportunity.id,
      opportunityName: opportunity.name ?? '',
      sourceStageId: '76877b78-3b70-4e1c-9b9e-ea5cd7e7052e',
      targetPipelineId,
      targetStageId
    });
  }
}
return [...selected.values()].map(json => ({ json }));"""},
    "id": str(uuid.uuid4()), "name": compare_name,
    "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [1450, 220],
}
nodes.extend([aggregate, source_search, compare])

loop = next(node for node in nodes if node["name"] == loop_name)
wait = next(node for node in nodes if node["name"] == "Esperar 1.5 segundos")
move = next(node for node in nodes if node["name"] == "Mover al pipeline y stage destino")
done = next(node for node in nodes if node["name"] == "FASE 2 terminada")
loop["position"] = [1690, 220]
done["position"] = [1930, 110]
wait["position"] = [1930, 330]
move["position"] = [2170, 330]

# Keep the working first phase and replace everything after the FUA download.
connections = {
    "Ejecutar FASE 2 manualmente": {"main": [[{"node": "Leer Contact ID y RFC del Sheet", "type": "main", "index": 0}]]},
    "Leer Contact ID y RFC del Sheet": {"main": [[{"node": "Configurar solo pipeline FUA", "type": "main", "index": 0}]]},
    "Configurar solo pipeline FUA": {"main": [[{"node": "Descargar oportunidades pipeline FUA", "type": "main", "index": 0}]]},
    "Descargar oportunidades pipeline FUA": {"main": [[{"node": aggregate_name, "type": "main", "index": 0}]]},
    aggregate_name: {"main": [[{"node": source_search_name, "type": "main", "index": 0}]]},
    source_search_name: {"main": [[{"node": compare_name, "type": "main", "index": 0}]]},
    compare_name: {"main": [[{"node": loop_name, "type": "main", "index": 0}]]},
    loop_name: {"main": [
        [{"node": done["name"], "type": "main", "index": 0}],
        [{"node": wait["name"], "type": "main", "index": 0}],
    ]},
    wait["name"]: {"main": [[{"node": move["name"], "type": "main", "index": 0}]]},
    move["name"]: {"main": [[{"node": loop_name, "type": "main", "index": 0}]]},
}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "FASE 2 - Cruzar FUA y stage origen para mover",
    "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "individualContactLookupRemoved": True,
    "sourceStageId": "76877b78-3b70-4e1c-9b9e-ea5cd7e7052e",
    "excludePipelineId": "FUA73YGtOIuzqGWhf3c3",
    "targetPipelineId": "zOvZfrZhx9CizWRMOjIP",
    "targetStageId": "2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac",
}, indent=2, ensure_ascii=False))
