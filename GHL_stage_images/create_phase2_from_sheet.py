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
        content = response.read().decode("utf-8")
    return json.loads(content) if content else None


def node(name, node_type, parameters, position, type_version, **extra):
    result = {
        "parameters": parameters, "id": str(uuid.uuid4()), "name": name,
        "type": node_type, "typeVersion": type_version, "position": position,
    }
    result.update(extra)
    return result


manual = node("Ejecutar FASE 2 manualmente", "n8n-nodes-base.manualTrigger", {}, [0, 260], 1)
read_sheet = node(
    "Leer Contact ID y RFC del Sheet", "n8n-nodes-base.googleSheets",
    {
        "documentId": {
            "__rl": True, "value": "1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E", "mode": "list",
            "cachedResultName": "LEADS SIN PROCESAR",
            "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E/edit",
        },
        "sheetName": {
            "__rl": True, "value": "gid=0", "mode": "list", "cachedResultName": "Hoja 1",
            "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E/edit#gid=0",
        },
        "options": {},
    },
    [240, 260], 4.7,
    credentials={"googleSheetsOAuth2Api": {"id": "frP8awUUuEnoLq9D", "name": "Google Sheets account"}},
)

config = node(
    "Configurar pipelines a comparar", "n8n-nodes-base.code",
    {"jsCode": """const pipelines = [
  { pipelineId: 'FUA73YGtOIuzqGWhf3c3', role: 'exclude' },
  { pipelineId: 'nRkKocmkVuJDYGV5N22H', role: 'exclude' },
  { pipelineId: 'dUYKSt8FLLuvutkBf8nQ', role: 'source' }
];
return pipelines.map(pipeline => ({ json: {
  ...pipeline,
  locationId: 'rOffiuhlTR58AGMnG1BF'
} }));"""},
    [480, 260], 2,
)

search = node(
    "Descargar oportunidades de los 3 pipelines", "n8n-nodes-base.httpRequest",
    {
        "url": "https://services.leadconnectorhq.com/opportunities/search",
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendQuery": True,
        "queryParameters": {"parameters": [
            {"name": "locationId", "value": "={{ $json.locationId }}"},
            {"name": "pipelineId", "value": "={{ $json.pipelineId }}"},
            {"name": "status", "value": "all"},
            {"name": "limit", "value": "100"},
        ]},
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "Accept", "value": "application/json"},
            {"name": "Version", "value": "v3"},
        ]},
        "options": {
            "batching": {"batch": {"batchSize": 1, "batchInterval": 1500}},
            "pagination": {"pagination": {
                "parameters": {"parameters": [{"name": "page", "value": "={{ $pageCount + 1 }}"}]},
                "paginationCompleteWhen": "other",
                "completeExpression": "={{ ($response.body.opportunities || []).length < 100 }}",
                "limitPagesFetched": True, "maxRequests": 1000, "requestInterval": 3000,
            }},
        },
    },
    [720, 260], 4.2,
    retryOnFail=True, maxTries=5, waitBetweenTries=10000,
    credentials={"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
)

compare = node(
    "Cruzar Sheet y excluir otros pipelines", "n8n-nodes-base.code",
    {"jsCode": """const SOURCE = 'dUYKSt8FLLuvutkBf8nQ';
const EXCLUDE = new Set(['FUA73YGtOIuzqGWhf3c3', 'nRkKocmkVuJDYGV5N22H']);
const TARGET_PIPELINE = 'zOvZfrZhx9CizWRMOjIP';
const TARGET_STAGE = '2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac';

const sheetContactIds = new Set(
  $('Leer Contact ID y RFC del Sheet').all()
    .map(item => String(item.json.CONTACTO ?? item.json.contacto ?? item.json.contactId ?? '').trim())
    .filter(Boolean)
);

const opportunities = [];
for (const page of $input.all()) {
  opportunities.push(...(page.json.opportunities ?? page.json.body?.opportunities ?? []));
}

const excludedContacts = new Set();
for (const opportunity of opportunities) {
  const pipelineId = opportunity.pipelineId;
  const contactId = opportunity.contactId ?? opportunity.contact?.id;
  if (contactId && EXCLUDE.has(pipelineId)) excludedContacts.add(contactId);
}

const selected = new Map();
for (const opportunity of opportunities) {
  const contactId = opportunity.contactId ?? opportunity.contact?.id;
  if (!opportunity.id || !contactId || opportunity.pipelineId !== SOURCE) continue;
  if (!sheetContactIds.has(contactId) || excludedContacts.has(contactId) || selected.has(contactId)) continue;
  selected.set(contactId, {
    opportunityId: opportunity.id,
    opportunityName: opportunity.name ?? '',
    contactId,
    sourcePipelineId: SOURCE,
    targetPipelineId: TARGET_PIPELINE,
    targetStageId: TARGET_STAGE
  });
}
return [...selected.values()].map(json => ({ json }));"""},
    [970, 260], 2,
)

loop = node("Mover uno por uno", "n8n-nodes-base.splitInBatches", {"batchSize": 1, "options": {}}, [1210, 260], 3)
wait = node(
    "Esperar 1.5 segundos", "n8n-nodes-base.wait", {"amount": 1.5, "unit": "seconds"}, [1450, 360], 1.1,
    webhookId=str(uuid.uuid4()),
)
move = node(
    "Mover al pipeline y stage destino", "n8n-nodes-base.httpRequest",
    {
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
    [1690, 360], 4.2,
    retryOnFail=True, maxTries=5, waitBetweenTries=10000,
    credentials={"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
)
done = node("FASE 2 terminada", "n8n-nodes-base.noOp", {}, [1450, 150], 1)

nodes = [manual, read_sheet, config, search, compare, loop, wait, move, done]
connections = {
    manual["name"]: {"main": [[{"node": read_sheet["name"], "type": "main", "index": 0}]]},
    read_sheet["name"]: {"main": [[{"node": config["name"], "type": "main", "index": 0}]]},
    config["name"]: {"main": [[{"node": search["name"], "type": "main", "index": 0}]]},
    search["name"]: {"main": [[{"node": compare["name"], "type": "main", "index": 0}]]},
    compare["name"]: {"main": [[{"node": loop["name"], "type": "main", "index": 0}]]},
    loop["name"]: {"main": [
        [{"node": done["name"], "type": "main", "index": 0}],
        [{"node": wait["name"], "type": "main", "index": 0}],
    ]},
    wait["name"]: {"main": [[{"node": move["name"], "type": "main", "index": 0}]]},
    move["name"]: {"main": [[{"node": loop["name"], "type": "main", "index": 0}]]},
}

created = api("/workflows", "POST", {
    "name": "FASE 2 - Mover desde Sheet excluyendo pipelines LIBRES",
    "nodes": nodes, "connections": connections, "settings": {"executionOrder": "v1"},
})
print(json.dumps({
    "id": created["id"], "name": created["name"], "active": created["active"],
    "sheet": "LEADS SIN PROCESAR / Hoja 1",
    "excludePipelines": ["FUA73YGtOIuzqGWhf3c3", "nRkKocmkVuJDYGV5N22H"],
    "sourcePipeline": "dUYKSt8FLLuvutkBf8nQ",
    "targetPipeline": "zOvZfrZhx9CizWRMOjIP",
    "targetStage": "2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac",
    "delaySeconds": 1.5,
}, indent=2, ensure_ascii=False))
